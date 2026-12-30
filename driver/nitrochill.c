// SPDX-License-Identifier: GPL-2.0-only
/*
 * NitroChill, a scoped WMI interface for the Acer Nitro AN515-45.
 * Protocol references and credits in README.md. No direct EC access.
 */
#include <linux/acpi.h>
#include <linux/dmi.h>
#include <linux/hex.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/pm.h>
#include <linux/slab.h>
#include <linux/unaligned.h>
#include <linux/wmi.h>
#include <linux/workqueue.h>

#define GAMING_GUID "7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56"
#define SET_LED 2
#define SYS_INFO 5
#define ZONE_COLOR 6
#include "fan_commands.h"
#define LIGHT_EFFECT 20
#define LEASE (15 * HZ)

struct chill {
	struct wmi_device *wdev;
	struct mutex lock;
	struct delayed_work expiry;
	unsigned long deadline;
	unsigned int duty;
	bool paused;
};

/* The Acer firmware can return a little-endian buffer or an ACPI integer. */
static int invoke(struct chill *c, u32 method, void *payload, size_t len, u64 *value)
{
	struct acpi_buffer in = { len, payload };
	struct acpi_buffer out = { ACPI_ALLOCATE_BUFFER, NULL };
	union acpi_object *obj;
	acpi_status status;
	int err = 0;

	status = wmidev_evaluate_method(c->wdev, 0, method, &in, &out);
	obj = out.pointer;
	if (ACPI_FAILURE(status)) {
		err = -EIO;
		goto done;
	}
	if (!value)
		goto done; /* Lighting methods don't have a reliable return value. */
	if (!obj) {
		err = -ENODATA;
		goto done;
	}
	if (obj->type == ACPI_TYPE_INTEGER)
		*value = obj->integer.value;
	else if (obj->type == ACPI_TYPE_BUFFER && obj->buffer.length >= 8)
		*value = get_unaligned_le64(obj->buffer.pointer);
	else if (obj->type == ACPI_TYPE_BUFFER && obj->buffer.length >= 4)
		*value = get_unaligned_le32(obj->buffer.pointer);
	else
		err = -EPROTO;
	if (!err && (*value & 0xff))
		err = -EIO;
done:
	kfree(obj);
	return err;
}

static int fan_request(void *context, unsigned int method, unsigned int value)
{
	__le64 payload = cpu_to_le64(value);
	u64 result;

	return invoke(context, method, &payload, sizeof(payload), &result);
}

static int set_fans(struct chill *c, unsigned int duty)
{
	int err = nc_apply(c, fan_request, c->duty, duty);

	/* The transport can fail after accepting a write. Unknown state must
	 * never count as a successful refresh or skip a subsequent Auto. */
	if (err) {
		c->duty = 101;
		if (duty && !nc_apply(c, fan_request, c->duty, 0))
			c->duty = 0;
	} else {
		c->duty = duty;
	}
	return err;
}

static void expire(struct work_struct *work)
{
	struct chill *c = container_of(to_delayed_work(work), struct chill, expiry);

	mutex_lock(&c->lock);
	if (c->duty && !c->paused) {
		unsigned long now = jiffies;

		if (time_before(now, c->deadline)) {
			mod_delayed_work(system_wq, &c->expiry, c->deadline - now);
		} else if (set_fans(c, 0)) {
			dev_err_ratelimited(&c->wdev->dev, "Auto failed, retrying\n");
			mod_delayed_work(system_wq, &c->expiry, 5 * HZ);
		}
	}
	mutex_unlock(&c->lock);
}

static ssize_t cooling_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	struct chill *c = dev_get_drvdata(dev);
	unsigned int duty = READ_ONCE(c->duty);

	if (duty == 101)
		return -EIO;
	if (duty && duty < 100)
		return sysfs_emit(buf, "%u\n", duty);
	return sysfs_emit(buf, "%s\n", duty ? "turbo" : "auto");
}

static ssize_t cooling_store(struct device *dev, struct device_attribute *attr,
				 const char *buf, size_t count)
{
	struct chill *c = dev_get_drvdata(dev);
	unsigned int duty;
	int err = 0;

	if (sysfs_streq(buf, "turbo"))
		duty = 100;
	else if (sysfs_streq(buf, "auto"))
		duty = 0;
	else if (kstrtouint(buf, 10, &duty) || !nc_valid(duty))
		return -EINVAL;

	mutex_lock(&c->lock);
	if (c->paused) {
		mutex_unlock(&c->lock);
		return -EBUSY;
	}
	err = set_fans(c, duty);
	if (c->duty) {
		/* Bound an intermediate setting to two missed polls plus margin. */
		unsigned long delay = err ? HZ : (duty < 100 ? 8 * HZ : LEASE);

		c->deadline = jiffies + delay;
		mod_delayed_work(system_wq, &c->expiry, delay);
	}
	mutex_unlock(&c->lock);
	if (err)
		return err;
	return count;
}
static DEVICE_ATTR_RW(cooling);

static ssize_t steps_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "70 75 80 85 90 95\n");
}
static DEVICE_ATTR_RO(steps);

static int sensor(struct chill *c, u8 index)
{
	__le64 req = cpu_to_le64(1 | ((u64)index << 8));
	u64 result;
	int err = invoke(c, SYS_INFO, &req, sizeof(req), &result);

	return err ? -1 : (int)((result >> 8) & 0xffff);
}

static ssize_t telemetry_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	struct chill *c = dev_get_drvdata(dev);
	int cpu, gpu, temp;

	mutex_lock(&c->lock);
	if (c->paused) {
		mutex_unlock(&c->lock);
		return -EBUSY;
	}
	cpu = sensor(c, 2);
	gpu = sensor(c, 6);
	temp = sensor(c, 10);
	mutex_unlock(&c->lock);
	return sysfs_emit(buf, "%d %d %d\n", cpu, gpu, temp);
}
static DEVICE_ATTR(telemetry, 0400, telemetry_show, NULL);

/* 16 bytes as hex: mode, speed, brightness, direction, four RGB triples.
 * Construct all firmware payloads here, never accept raw ACPI commands.
 */
static ssize_t lighting_store(struct device *dev, struct device_attribute *attr,
			      const char *buf, size_t count)
{
	struct chill *c = dev_get_drvdata(dev);
	u8 config[16], fx[16] = { 0 };
	__le64 wake = cpu_to_le64(8ULL | (15ULL << 40));
	__le64 query = 0;
	int i, err;

	if ((count != 32 && !(count == 33 && buf[32] == '\n')) ||
	    hex2bin(config, buf, sizeof(config)))
		return -EINVAL;
	if (config[0] > 5 || config[1] < 1 || config[1] > 9 ||
	    config[2] > 100 || config[3] < 1 || config[3] > 2)
		return -EINVAL;

	fx[0] = config[0];
	fx[2] = config[2];
	fx[9] = 1;
	if (fx[0]) {
		fx[1] = config[1];
		fx[3] = fx[0] == 3 ? 8 : 0;
		fx[4] = config[3];
		memcpy(&fx[5], &config[4], 3);
	}
	mutex_lock(&c->lock);
	if (c->paused) {
		err = -EBUSY;
		goto done;
	}
	err = invoke(c, SYS_INFO, &query, sizeof(query), NULL);
	if (!err)
		err = invoke(c, SET_LED, &wake, sizeof(wake), NULL);
	if (!err)
		err = invoke(c, LIGHT_EFFECT, fx, sizeof(fx), NULL);
	/* On V1.14 static mode must come before the four 4-byte zone writes. */
	if (!fx[0]) {
		for (i = 0; !err && i < 4; ++i) {
			u8 zone[4] = { BIT(i) };

			memcpy(&zone[1], &config[4 + i * 3], 3);
			err = invoke(c, ZONE_COLOR, zone, sizeof(zone), NULL);
		}
	}
done:
	mutex_unlock(&c->lock);
	if (err)
		return err;
	return count;
}
static DEVICE_ATTR_WO(lighting);

static struct attribute *chill_attrs[] = {
	&dev_attr_cooling.attr, &dev_attr_steps.attr, &dev_attr_telemetry.attr,
	&dev_attr_lighting.attr, NULL
};
ATTRIBUTE_GROUPS(chill);

static int chill_probe(struct wmi_device *wdev, const void *context)
{
	struct chill *c;

	if (!dmi_match(DMI_SYS_VENDOR, "Acer") ||
	    !dmi_match(DMI_PRODUCT_NAME, "Nitro AN515-45") ||
	    !dmi_match(DMI_BOARD_NAME, "Scala_CAS"))
		return -ENODEV;
	c = devm_kzalloc(&wdev->dev, sizeof(*c), GFP_KERNEL);
	if (!c)
		return -ENOMEM;
	c->wdev = wdev;
	mutex_init(&c->lock);
	INIT_DELAYED_WORK(&c->expiry, expire);
	dev_set_drvdata(&wdev->dev, c);
	return 0;
}

static int pause_chill(struct device *dev)
{
	struct chill *c = dev_get_drvdata(dev);
	int err = 0;

	mutex_lock(&c->lock);
	c->paused = true;
	if (c->duty)
		err = set_fans(c, 0);
	mutex_unlock(&c->lock);
	cancel_delayed_work_sync(&c->expiry);
	if (err)
		dev_err(dev, "Could not return fans to Auto\n");
	return 0;
}

static int resume_chill(struct device *dev)
{
	struct chill *c = dev_get_drvdata(dev);

	mutex_lock(&c->lock);
	c->paused = false;
	if (c->duty && set_fans(c, 0))
		mod_delayed_work(system_wq, &c->expiry, HZ);
	mutex_unlock(&c->lock);
	return 0;
}

static void stop_chill(struct wmi_device *wdev)
{
	pause_chill(&wdev->dev);
}

static DEFINE_SIMPLE_DEV_PM_OPS(chill_pm, pause_chill, resume_chill);
static const struct wmi_device_id chill_id[] = { { GAMING_GUID }, {} };
static struct wmi_driver chill_driver = {
	.driver = {
		.name = "nitrochill",
		.dev_groups = chill_groups,
		.pm = pm_sleep_ptr(&chill_pm),
	},
	.id_table = chill_id,
	.no_singleton = true,
	.probe = chill_probe,
	.remove = stop_chill,
	.shutdown = stop_chill,
};
module_wmi_driver(chill_driver);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("NitroChill fan boost and keyboard lighting for Acer Nitro AN515-45");

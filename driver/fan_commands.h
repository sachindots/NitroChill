// SPDX-License-Identifier: GPL-2.0-only
/* Shared with tests/fan_commands.c. Caller serializes all firmware calls.
 * 0 = Auto, 100 = Turbo, 70..95 = matched duty in five-point steps. */
#ifndef NITROCHILL_FAN_COMMANDS_H
#define NITROCHILL_FAN_COMMANDS_H
#define NC_MODE 14
#define NC_DUTY 16
typedef int (*nc_send)(void *context, unsigned int method, unsigned int value);

static inline int nc_valid(unsigned int duty)
{
	return !duty || duty == 100 ||
	       (duty >= 70 && duty <= 95 && duty % 5 == 0);
}

static inline int nc_apply(void *ctx, nc_send send, unsigned int before,
			   unsigned int duty)
{
	unsigned int mode = duty == 0 ? 1 : (duty == 100 ? 2 : 3);
	int err;

	if (!nc_valid(duty))
		return -EINVAL;
	if (before == duty)
		return 0;
	/* Acer gaming WMI mode bits select fans 0 and 3. The duty method
	 * addresses the same fans by one-based IDs 1 and 4. */
	if (mode != 3 || !before || before >= 100) {
		err = send(ctx, NC_MODE, 9 | (mode << 16) | (mode << 22));
		if (err || mode != 3)
			return err;
	}
	err = send(ctx, NC_DUTY, (duty << 8) | 1);
	if (!err)
		err = send(ctx, NC_DUTY, (duty << 8) | 4);
	if (err)
		send(ctx, NC_MODE, 0x410009);
	return err;
}
#endif

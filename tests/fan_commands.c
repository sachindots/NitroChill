// SPDX-License-Identifier: GPL-2.0-only
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include "../driver/fan_commands.h"

static unsigned int commands[4][2];
static int count, fail;

static int fake(void *ctx, unsigned int method, unsigned int value)
{
	(void)ctx;
	assert(count < 4);
	commands[count][0] = method;
	commands[count++][1] = value;
	return count == fail ? -EIO : 0;
}

int main(void)
{
	unsigned int d;
	for (d = 1; d < 256; ++d) {
		count = 0;
		if (d < 70 || d > 100 || d % 5) {
			assert(nc_apply(NULL, fake, 0, d) == -EINVAL && !count);
			continue;
		}
		assert(!nc_apply(NULL, fake, 0, d));
		assert(commands[0][0] == 14);
		if (d == 100) {
			assert(count == 1 && commands[0][1] == 0x820009);
			continue;
		}
		assert(count == 3 && commands[0][1] == 0xc30009);
		assert(commands[1][0] == 16 && commands[1][1] == 256*d+1);
		assert(commands[2][0] == 16 && commands[2][1] == 256*d+4);
		count = 0;
		assert(!nc_apply(NULL, fake, d, d) && !count);
		assert(!nc_apply(NULL, fake, d, 0) && count == 1 && commands[0][1] == 0x410009);
	}
	count = 0;
	assert(!nc_apply(NULL, fake, 70, 75) && count == 2);
	for (fail = 2; fail <= 3; ++fail) {
		count = 0;
		assert(nc_apply(NULL, fake, 0, 70) == -EIO);
		assert(count == fail+1 && commands[fail][1] == 0x410009);
	}
	puts("Fan command bounds, mode changes, renewal and partial failure recovery passed.");
}

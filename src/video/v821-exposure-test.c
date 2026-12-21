#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>

static void interrupted(int sig) { (void)sig; }

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);

    int fd = open("/dev/v4l-subdev0", O_RDWR);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    struct v4l2_control c = {
        .id = V4L2_CID_EXPOSURE
    };

    if (ioctl(fd, VIDIOC_G_CTRL, &c) < 0) {
        perror("Get exposure");
        close(fd);
        return 1;
    }

    int original = c.value;
    if (original < 256 || original > 1048576) {
        puts("Unexpected exposure; aborting");
        close(fd);
        return 1;
    }

    signal(SIGINT, interrupted);
    signal(SIGTERM, interrupted);

    printf("Original exposure: %d\n", original);

    c.value = original / 4;
    printf("Testing exposure: %d\n", c.value);

    if (ioctl(fd, VIDIOC_S_CTRL, &c) < 0) {
        perror("Set exposure");
        close(fd);
        return 1;
    }

    if (ioctl(fd, VIDIOC_G_CTRL, &c) == 0)
        printf("Readback: %d\n", c.value);

    puts("Watch the live video for 8 seconds...");
    sleep(8);

    c.value = original;
    if (ioctl(fd, VIDIOC_S_CTRL, &c) < 0) {
        perror("Restore exposure");
        close(fd);
        return 1;
    }

    printf("Restored exposure: %d\n", original);
    close(fd);
    return 0;
}

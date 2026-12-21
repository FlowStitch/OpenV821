#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>

#define MOTOR_STOP   0x80044D01u
#define MOTOR_MOVE   0x80044D03u
#define MOTOR_STATUS 0x80044D04u
#define MOTOR_SPEED  0x80044D05u

static int status(int fd)
{
    int32_t s[5] = {0};

    if (ioctl(fd, MOTOR_STATUS, s) < 0) {
        perror("Motor status");
        return 1;
    }

    printf("X=%d Y=%d Flag=%d SpeedX=%d SpeedY=%d\n",
           s[0], s[1], s[2], s[3], s[4]);

    return 0;
}


static int stop_if_requested(int fd)
{
    const char *request = getenv("V821_PTZ_STOP_FILE");
    if (!request || access(request, F_OK) < 0)
        return 0;

    if (ioctl(fd, MOTOR_STOP, 0) < 0)
        perror("Motor stop");
    return 1;
}

static int wait_idle(int fd)
{
    int32_t st[5];

    for (int i = 0; i < 200; i++) {
        if (stop_if_requested(fd))
            return 1;
        if (ioctl(fd, MOTOR_STATUS, st) < 0) {
            perror("Motor status");
            ioctl(fd, MOTOR_STOP, 0);
            return 1;
        }

        if (st[2] == 0)
            return 0;

        usleep(25000);
    }

    fprintf(stderr, "Movement timeout; stopping motors\n");
    ioctl(fd, MOTOR_STOP, 0);
    return 1;
}

static int number(const char *s, int min, int max)
{
    char *end;
    long n = strtol(s, &end, 10);

    if (!*s || *end || n < min || n > max) {
        fprintf(stderr, "Invalid value: %s\n", s);
        exit(1);
    }

    return (int)n;
}

int main(int argc, char **argv)
{
    int32_t data[2] = {0};
    int ret = 0;

    if (argc < 2) {
        printf("V821 Independent PTZ Controller\n");
        printf("status | stop | x+ N | x- N | y+ N | y- N\n");
        printf("speed X Y\n");
        return 0;
    }

    int fd = open("/dev/motor", O_RDWR);

    if (fd < 0) {
        perror("/dev/motor");
        return 1;
    }

    if (!strcmp(argv[1], "status")) {
        ret = status(fd);
    }
    else if (!strcmp(argv[1], "stop")) {
        if (ioctl(fd, MOTOR_STOP, 0) < 0) {
            perror("Motor stop");
            ret = 1;
        }
    }
    else if (!strcmp(argv[1], "speed") && argc == 4) {
        data[0] = number(argv[2], 25, 900);
        data[1] = number(argv[3], 25, 900);

        if (ioctl(fd, MOTOR_SPEED, data) < 0) {
            perror("Motor speed");
            ret = 1;
        }
    }


    else if (!strcmp(argv[1], "rebase") && argc == 4) {
        int32_t st[5];
        int32_t pos[4] = {
            number(argv[2], 0, 4096),
            number(argv[3], 0, 4096),
            0, 0
        };
        if (ioctl(fd, MOTOR_STATUS, st) < 0 || st[2]) {
            fprintf(stderr, "Motor busy or unavailable\n");
            close(fd);
            return 1;
        }
        if (ioctl(fd, 0x80044D09u, pos) < 0) {
            perror("Rebase");
            ret = 1;
        }
    }
    else if (!strcmp(argv[1], "goto") && argc == 4) {
        int32_t st[5];

        if (ioctl(fd, MOTOR_STATUS, st) < 0) {
            perror("Motor status");
            close(fd);
            return 1;
        }

        if (st[2]) {
            fprintf(stderr, "Motor busy\n");
            close(fd);
            return 1;
        }

        data[0] = number(argv[2], 0, 4096) - st[0];
        data[1] = number(argv[3], 0, 4096) - st[1];

        if (abs(data[0]) > 100 || abs(data[1]) > 100) {
            fprintf(stderr, "Calibration pending: maximum 100 steps per axis\n");
            close(fd);
            return 1;
        }

        if (data[0] || data[1]) {
            if (ioctl(fd, MOTOR_MOVE, data) < 0) {
                perror("Motor move");
                ret = 1;
            } else {
                ret = wait_idle(fd);
            }
        }
    }
    else if (!strcmp(argv[1], "move") && argc == 4) {
        data[0] = number(argv[2], -100, 100);
        data[1] = number(argv[3], -100, 100);

        if (stop_if_requested(fd)) {
            ret = 1;
        } else if (ioctl(fd, MOTOR_MOVE, data) < 0) {
            perror("Motor move");
            ret = 1;
        } else {

            ret = wait_idle(fd);

        }
    }
    else if (argc == 3 &&
             (!strcmp(argv[1], "x+") ||
              !strcmp(argv[1], "x-") ||
              !strcmp(argv[1], "y+") ||
              !strcmp(argv[1], "y-"))) {

        int steps = number(argv[2], 1, 100);

        if (!strcmp(argv[1], "x+")) data[0] = steps;
        if (!strcmp(argv[1], "x-")) data[0] = -steps;
        if (!strcmp(argv[1], "y+")) data[1] = steps;
        if (!strcmp(argv[1], "y-")) data[1] = -steps;

        if (ioctl(fd, MOTOR_MOVE, data) < 0) {
            perror("Motor move");
            ret = 1;
        } else {
            ret = wait_idle(fd);
        }
    }
    else {
        fprintf(stderr, "Invalid command\n");
        close(fd);
        return 1;
    }

    if (!ret && strcmp(argv[1], "status"))
        ret = status(fd);

    close(fd);
    return ret;
}

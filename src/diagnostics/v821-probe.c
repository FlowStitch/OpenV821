typedef unsigned int u32;

static long syscall3(long n, long x, long y, long z)
{
    register long a0 asm("a0") = x;
    register long a1 asm("a1") = y;
    register long a2 asm("a2") = z;
    register long a7 asm("a7") = n;
    asm volatile("ecall" : "+r"(a0) : "r"(a1), "r"(a2), "r"(a7) : "memory");
    return a0;
}

static void print(const char *s)
{
    unsigned n = 0;
    while (s[n]) n++;
    syscall3(64, 1, (long)s, n);
}

static void hex(u32 v)
{
    char b[11] = "0x00000000";
    const char *h = "0123456789ABCDEF";
    for (int i = 0; i < 8; i++)
        b[9-i] = h[(v >> (i*4)) & 15];
    print(b);
}

static struct {
    char driver[16];
    char card[32];
    char bus_info[32];
    u32 version;
    u32 capabilities;
    u32 device_caps;
    u32 reserved[3];
} cap;

static struct {
    u32 index, type, flags;
    char description[32];
    u32 pixelformat;
    u32 reserved[4];
} fmt;

static void probe(const char *path)
{
    print("\nDevice: "); print(path); print("\n");
    long fd = syscall3(56, -100, (long)path, 0);

    if (fd < 0) {
        print("OPEN FAILED: "); hex(fd); print("\n");
        return;
    }

    long r = syscall3(29, fd, 0x80685600, (long)&cap);

    if (r < 0) {
        print("QUERYCAP FAILED: "); hex(r); print("\n");
    } else {
        print("Driver: "); print(cap.driver); print("\n");
        print("Card: "); print(cap.card); print("\n");
        print("Bus: "); print(cap.bus_info); print("\n");
        print("Version: "); hex(cap.version); print("\n");
        print("Capabilities: "); hex(cap.capabilities); print("\n");
        print("Device caps: "); hex(cap.device_caps); print("\n");

        for (u32 type = 1; type <= 9; type += 8) {
            print("Buffer type: "); hex(type); print("\n");
            for (u32 i = 0; i < 32; i++) {
                volatile char *p = (volatile char *)&fmt;
                for (u32 j = 0; j < sizeof(fmt); j++) p[j] = 0;
                fmt.index = i;
                fmt.type = type;

                if (syscall3(29, fd, 0xc0405602, (long)&fmt) < 0)
                    break;

                char fourcc[5];
                for (int k = 0; k < 4; k++)
                    fourcc[k] = (fmt.pixelformat >> (8*k)) & 255;
                fourcc[4] = 0;

                print("Format: "); print(fourcc);
                print(" - "); print(fmt.description); print("\n");
            }
        }
    }

    syscall3(57, fd, 0, 0);
}

void _start(void)
{
    print("V821 Independent V4L2 Probe\n");
    probe("/dev/video0");
    probe("/dev/video4");
    print("\nPROBE COMPLETE\n");
    syscall3(93, 0, 0, 0);
    for (;;) {}
}

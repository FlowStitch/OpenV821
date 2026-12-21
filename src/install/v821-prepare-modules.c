/* Generate a verified module pair without modifying the stock firmware. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#define OUTPUT "openv821-modules"
#define MAX_MODULE (512 * 1024)

struct patch { size_t offset; uint8_t before, after; };
struct module {
    const char *source, *output;
    size_t size;
    const char *stock_hash, *patched_hash;
    size_t count;
    const struct patch *changes;
};
static const struct module modules[] = {
#include "module_patches.inc"
};

static int transfer(int fd, void *buffer, size_t size, int writing)
{
    uint8_t *bytes = buffer;
    while (size) {
        ssize_t amount = writing ? write(fd, bytes, size) : read(fd, bytes, size);
        if (amount < 0 && errno == EINTR)
            continue;
        if (amount <= 0)
            return -1;
        bytes += amount;
        size -= (size_t)amount;
    }
    return 0;
}

static int digest_matches(void *data, size_t size, const char *hash)
{
    int input[2], output[2];
    if (pipe2(input, O_CLOEXEC) < 0)
        return 0;
    if (pipe2(output, O_CLOEXEC) < 0) {
        close(input[0]);
        close(input[1]);
        return 0;
    }
    pid_t child = fork();
    if (child == 0) {
        if (dup2(input[0], STDIN_FILENO) >= 0 && dup2(output[1], STDOUT_FILENO) >= 0) {
#ifdef V821_OFFLINE_FIXTURE
            execl("/usr/bin/sha256sum", "sha256sum", (char *)NULL);
#else
            execl("/media/openv821-bootstrap/bin/busybox", "busybox", "sha256sum", (char *)NULL);
#endif
        }
        _exit(127);
    }
    close(input[0]);
    close(output[1]);
    int written = child > 0 && transfer(input[1], data, size, 1) == 0;
    close(input[1]);
    char result[68];
    int read_ok = transfer(output[0], result, sizeof(result), 0) == 0;
    close(output[0]);
    int status;
    if (child < 0)
        return 0;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    return written && read_ok && waited == child && WIFEXITED(status)
        && WEXITSTATUS(status) == 0 && memcmp(result, hash, 64) == 0
        && memcmp(result + 64, "  -\n", 4) == 0;
}

static int load(int directory, const char *name, void *data, size_t size)
{
    int fd = openat(directory, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return -1;
    struct stat info;
    uint8_t extra;
    int valid = fstat(fd, &info) == 0 && S_ISREG(info.st_mode)
        && info.st_size == (off_t)size && transfer(fd, data, size, 0) == 0
        && read(fd, &extra, 1) == 0;
    close(fd);
    return valid ? 0 : -1;
}

static int verify_existing(int directory, void *data)
{
    for (size_t i = 0; i < sizeof(modules) / sizeof(*modules); i++) {
        const struct module *m = &modules[i];
        if (load(directory, m->output, data, m->size) != 0
            || !digest_matches(data, m->size, m->patched_hash))
            return 0;
    }
    return 1;
}

static int fail(const char *message)
{
    /* Only constant strings or approved module names reach the status output. */
    fprintf(stderr, "Module preparation: %s\n", message);
    printf("{\"state\":\"failed\",\"reason\":\"%s\"}\n", message);
    return 1;
}

static const char *stage_modules(int source, int stage, uint8_t *data)
{
    for (size_t i = 0; i < sizeof(modules) / sizeof(*modules); i++) {
        const struct module *m = &modules[i];
        if (m->size > MAX_MODULE || load(source, m->source, data, m->size) != 0
            || !digest_matches(data, m->size, m->stock_hash)) {
            fprintf(stderr, "Stock module missing, invalid or mismatched: %s\n", m->source);
            return "Stock module validation failed";
        }
        for (size_t p = 0; p < m->count; p++) {
            const struct patch *change = &m->changes[p];
            if (data[change->offset] != change->before)
                return "Unexpected original module byte";
            data[change->offset] = change->after;
        }
        if (!digest_matches(data, m->size, m->patched_hash))
            return "Patched module digest mismatch";
        int fd = openat(stage, m->output, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                        0600);
        if (fd < 0)
            return "Cannot create staged module";
        int saved = transfer(fd, data, m->size, 1) == 0 && fsync(fd) == 0;
        if (close(fd) < 0 || !saved)
            return "Cannot write staged module";
    }
    return NULL;
}

static int prepare(const char *source_path, const char *destination)
{
    int sd = open(destination, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (sd < 0)
        return fail("SD mount unavailable");
#ifndef V821_OFFLINE_FIXTURE
    struct statfs filesystem;
    struct stat root, card;
    if (fstatfs(sd, &filesystem) < 0 || filesystem.f_type != MSDOS_SUPER_MAGIC
        || fstat(sd, &card) < 0 || stat("/", &root) < 0 || root.st_dev == card.st_dev)
        return fail("Expected a mounted FAT SD filesystem at /media");
#endif
    if (flock(sd, LOCK_EX | LOCK_NB) < 0)
        return fail("Another module preparation may be active");

    uint8_t *data = malloc(MAX_MODULE);
    if (!data)
        return fail("Insufficient memory");
    int existing = openat(sd, OUTPUT, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (existing >= 0) {
        if (!verify_existing(existing, data))
            return fail("Existing output failed validation");
        puts("{\"state\":\"already-prepared\"}");
        return 0;
    }
    if (errno != ENOENT)
        return fail("Cannot open the output directory");

    unsigned long long required = 65536;
    for (size_t i = 0; i < sizeof(modules) / sizeof(*modules); i++)
        required += modules[i].size;
    struct statvfs space;
    if (fstatvfs(sd, &space) < 0 || !space.f_frsize
        || space.f_bavail < (required + space.f_frsize - 1) / space.f_frsize)
        return fail("Insufficient SD storage");

    int source = open(source_path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (source < 0)
        return fail("Stock module directory unavailable");

    if (fchdir(sd) < 0)
        return fail("Cannot enter the SD mount");
    char pending[] = ".openv821-modules.XXXXXX";
    if (!mkdtemp(pending))
        return fail("Cannot create SD staging directory");
    int stage = openat(sd, pending, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    const char *error = "Cannot open SD staging directory";
    if (stage >= 0) {
        error = stage_modules(source, stage, data);
        if (!error && (!verify_existing(stage, data) || fsync(stage) < 0))
            error = "Staged pair verification or sync failed";
        if (!error && syscall(SYS_renameat2, sd, pending, sd, OUTPUT, RENAME_NOREPLACE) < 0)
            error = "Cannot publish staged pair";
        if (!error && fsync(sd) < 0)
            return fail("Published pair requires revalidation after SD sync failure");
        if (error)
            for (size_t i = 0; i < sizeof(modules) / sizeof(*modules); i++)
                unlinkat(stage, modules[i].output, 0);
        close(stage);
    }
    if (error) {
        unlinkat(sd, pending, AT_REMOVEDIR);
        return fail(error);
    }
    puts("{\"state\":\"prepared\"}");
    return 0;
}

int main(int argc, char **argv)
{
    signal(SIGPIPE, SIG_IGN);
#ifdef V821_OFFLINE_FIXTURE
    if (argc != 3)
        return fail("Expected stock and destination fixture directories");
    return prepare(argv[1], argv[2]);
#else
    (void)argv;
    if (argc != 1)
        return fail("Production utility accepts no path arguments");
    return prepare("/system/ko", "/media");
#endif
}

// libdpfuse.dylib: libfuse-t with lock/flock answered locally (DP-68).
// FUSE-T 1.2.9's SMB server passes every byte-range lock and flock() to the filesystem's lock/flock op. rclone's
// cgofuse has neither, the ENOSYS comes back as STATUS_UNSUCCESSFUL, and Office opens every file read-only.
// The SMB server keeps its own lock table (conflicts between clients still fail), so a 0 here is enough.
// rclone loads this through CGOFUSE_LIBFUSE_PATH; everything else is libfuse-t (re-exported).
#define FUSE_USE_VERSION 28
#define _FILE_OFFSET_BITS 64
#include <dlfcn.h>
#include <fcntl.h>
#include <string.h>
#include <fuse.h>

static int dp_lock(const char *path, struct fuse_file_info *fi, int cmd, struct flock *lk) {
    (void)path; (void)fi;
    if (cmd == F_GETLK) lk->l_type = F_UNLCK;  // nothing conflicts here; the SMB server decides
    return 0;
}

static int dp_flock(const char *path, struct fuse_file_info *fi, int op) {
    (void)path; (void)fi; (void)op;
    return 0;
}

int fuse_main_real(int argc, char *argv[], const struct fuse_operations *op, size_t op_size, void *data) {
    static int (*real)(int, char **, const struct fuse_operations *, size_t, void *);
    if (!real) {
        void *h = dlopen("/usr/local/lib/libfuse-t.dylib", RTLD_NOW);
        real = h ? (int (*)(int, char **, const struct fuse_operations *, size_t, void *))dlsym(h, "fuse_main_real") : 0;
        if (!real) return 1;
    }
    struct fuse_operations ops;
    memset(&ops, 0, sizeof ops);
    memcpy(&ops, op, op_size < sizeof ops ? op_size : sizeof ops);
    if (!ops.lock) ops.lock = dp_lock;
    if (!ops.flock) ops.flock = dp_flock;
    return real(argc, argv, &ops, sizeof ops, data);
}

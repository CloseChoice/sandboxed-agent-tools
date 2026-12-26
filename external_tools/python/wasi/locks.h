/* WASI has no file locks. Every attempt to lock reports ENOSYS, so callers notice. */
#include <errno.h>
#include <fcntl.h>
#include <sys/types.h>

#define LOCK_SH 1
#define LOCK_EX 2
#define LOCK_NB 4
#define LOCK_UN 8

#ifndef F_SETLK
#define F_SETLK 6
#define F_SETLKW 7
#define F_RDLCK 0
#define F_WRLCK 1
#define F_UNLCK 2
struct flock {
    short l_type, l_whence;
    off_t l_start, l_len;
    int l_pid;
};
#endif

static inline int no_locks(void) {
    errno = ENOSYS;
    return -1;
}

static inline int flock(int fd, int operation) {
    return no_locks();
}

/* wasi-libc does not check the argument of an unknown command, so stop locks here. */
#define fcntl(fd, command, argument) \
    ((command) == F_SETLK || (command) == F_SETLKW ? no_locks() : (fcntl)(fd, command, argument))

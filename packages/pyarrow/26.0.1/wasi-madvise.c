#include <stddef.h>

/* Arrow uses POSIX_MADV_WILLNEED as a prefetch hint. WASI's emulated mmap
 * already reads into allocated memory, so there is no paging to advise. */
__attribute__((visibility("hidden")))
int posix_madvise(void *address, size_t size, int advice) {
    (void)address;
    (void)size;
    (void)advice;
    return 0;
}

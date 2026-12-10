/* The componentizer's libc++abi is built without exception support, so a C++
 * `throw` in an extension module has nowhere to unwind to. Link these into
 * each C++ module: a thrown exception reports itself and traps the guest.
 * The C++ standard library's headers also reference functions that WASI
 * lacks; their stand-ins are here too. */
#include <stdio.h>
#include <stdlib.h>

__attribute__((visibility("hidden")))
void *__cxa_allocate_exception(size_t size) {
    return malloc(size);
}

__attribute__((visibility("hidden"), noreturn))
void __cxa_throw(void *exception, void *type, void (*destructor)(void *)) {
    (void)exception; (void)type; (void)destructor;
    fputs("fatal: C++ exception thrown in a native extension module\n", stderr);
    abort();
}

/* std::make_exception_ptr constructs an exception in place; reaching it means
 * an exception is about to be thrown. */
__attribute__((visibility("hidden"), noreturn))
void *__cxa_init_primary_exception(void *object, void *type, void (*destructor)(void *)) {
    __cxa_throw(object, type, destructor);
}

/* WASI has no fork(), so a fork handler can never run. */
__attribute__((visibility("hidden")))
int pthread_atfork(void (*prepare)(void), void (*parent)(void), void (*child)(void)) {
    (void)prepare; (void)parent; (void)child;
    return 0;
}

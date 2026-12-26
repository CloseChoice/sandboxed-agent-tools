/* A WASI component has no shared libraries to open at run time.
   `import ctypes` calls dlopen(NULL) for ctypes.pythonapi, so that one has to succeed. */
#include <Python.h>
#include <string.h>

static const char *error;

void *sat_dlopen(const char *name, int mode)
{
    (void)mode;
    if (!name)
        return (void *)1;
    error = "WASI cannot load shared libraries";
    return NULL;
}

void *sat_dlsym(void *handle, const char *name)
{
    /* Only the component's linked CPython, never a host symbol or library. */
    if (handle == (void *)1) {
#define EXPOSE(fn) if (strcmp(name, #fn) == 0) return (void *)(fn)
        EXPOSE(Py_GetVersion);
        EXPOSE(Py_IsInitialized);
        EXPOSE(PyLong_FromLong);
        EXPOSE(PyLong_AsLong);
        EXPOSE(PyUnicode_AsUTF8);
        EXPOSE(PyUnicode_FromString);
        EXPOSE(PyCapsule_GetName);
        EXPOSE(PyCapsule_GetPointer);
        EXPOSE(PyCapsule_IsValid);
        EXPOSE(Py_IncRef);
        EXPOSE(Py_DecRef);
#undef EXPOSE
    }
    error = "symbol not available in WASI Python";
    return NULL;
}

int sat_dlclose(void *handle)
{
    (void)handle;
    return 0;
}

const char *sat_dlerror(void)
{
    const char *result = error;
    error = NULL;
    return result;
}

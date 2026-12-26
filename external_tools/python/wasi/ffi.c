/* Calls C functions by the WebAssembly C ABI. See ffi.h for the limits. */
#include "ffi.h"
#include <stdlib.h>
#include <string.h>

typedef union { int32_t i; int64_t l; float f; double d; } slot;
#include "signatures.h"

#define TYPE(name, ctype, code) ffi_type ffi_type_##name = {sizeof(ctype), _Alignof(ctype), code, NULL}
ffi_type ffi_type_void = {1, 1, FFI_TYPE_VOID, NULL};
TYPE(uint8, uint8_t, FFI_TYPE_UINT8);
TYPE(sint8, int8_t, FFI_TYPE_SINT8);
TYPE(uint16, uint16_t, FFI_TYPE_UINT16);
TYPE(sint16, int16_t, FFI_TYPE_SINT16);
TYPE(uint32, uint32_t, FFI_TYPE_UINT32);
TYPE(sint32, int32_t, FFI_TYPE_SINT32);
TYPE(uint64, uint64_t, FFI_TYPE_UINT64);
TYPE(sint64, int64_t, FFI_TYPE_SINT64);
TYPE(float, float, FFI_TYPE_FLOAT);
TYPE(double, double, FFI_TYPE_DOUBLE);
TYPE(longdouble, long double, FFI_TYPE_LONGDOUBLE);
TYPE(pointer, void *, FFI_TYPE_POINTER);

#define ALIGN(n, a) (((n) + (a) - 1) / (a) * (a))

static ffi_status layout(ffi_type *type)
{
    if (type->type != FFI_TYPE_STRUCT || type->size)
        return FFI_OK;
    if (!type->elements)
        return FFI_BAD_TYPEDEF;
    for (ffi_type **e = type->elements; *e; e++) {
        if (layout(*e) != FFI_OK)
            return FFI_BAD_TYPEDEF;
        type->size = ALIGN(type->size, (*e)->alignment) + (*e)->size;
        if (type->alignment < (*e)->alignment)
            type->alignment = (*e)->alignment;
    }
    if (type->alignment)
        type->size = ALIGN(type->size, type->alignment);
    return FFI_OK;
}

/* A struct holding exactly one scalar travels as that scalar. */
static ffi_type *unwrap(ffi_type *type)
{
    ffi_type *t = type;
    while (t->type == FFI_TYPE_STRUCT && t->elements && t->elements[0] && !t->elements[1])
        t = t->elements[0];
    return t->type != FFI_TYPE_STRUCT && t->size == type->size ? t : type;
}

static int is_empty(ffi_type *type)
{
    return type->type == FFI_TYPE_STRUCT && type->elements && !type->elements[0];
}

/* 1 = i32, 2 = i64, 3 = f32, 4 = f64, 5 = memory */
static int kind(ffi_type *type)
{
    switch (type->type) {
    case FFI_TYPE_FLOAT: return 3;
    case FFI_TYPE_DOUBLE: return 4;
    case FFI_TYPE_UINT64: case FFI_TYPE_SINT64: return 2;
    case FFI_TYPE_LONGDOUBLE: case FFI_TYPE_STRUCT: return 5;
    default: return 1;
    }
}

static ffi_status prepare(ffi_cif *cif, ffi_abi abi, int variadic, unsigned fixed, unsigned nargs, ffi_type *rtype,
                          ffi_type **types)
{
    uint64_t key = 0;
    unsigned n = 0;
    if (abi != FFI_WASM32)
        return FFI_BAD_ABI;
    *cif = (ffi_cif){.abi = abi, .nargs = nargs, .arg_types = types, .rtype = rtype, .nfixedargs = fixed};
    if (layout(rtype) != FFI_OK)
        return FFI_BAD_TYPEDEF;
    int ret = rtype->type == FFI_TYPE_VOID || is_empty(rtype) ? 0 : kind(unwrap(rtype));
#define PUSH(k) do { if (n == SIGNATURE_MAX) return FFI_BAD_ARGTYPE; key = key * 5 + (k); n++; } while (0)
    if (ret == 5) {
        PUSH(1);
        ret = 0;
        cif->flags |= 1; /* the caller passes the address of the result */
    }
    for (unsigned i = 0; i < nargs; i++) {
        if (layout(types[i]) != FFI_OK)
            return FFI_BAD_TYPEDEF;
        ffi_type *t = unwrap(types[i]);
        if (is_empty(t))
            continue;
        if (i >= fixed) {
            int boxed = t->type == FFI_TYPE_STRUCT;
            unsigned align = boxed || t->alignment < 4 ? 4 : t->alignment;
            cif->bytes = ALIGN(cif->bytes, align) + (boxed || t->size < 4 ? 4 : t->size);
        } else if (t->type == FFI_TYPE_LONGDOUBLE) {
            PUSH(2);
            PUSH(2);
        } else {
            int k = kind(t);
            PUSH(k == 5 ? 1 : k);
        }
    }
    if (variadic) {
        PUSH(1); /* the address of the extra arguments */
        cif->flags |= 2;
    }
    key = key * 5 + ret;
    for (int low = 0, high = SIGNATURES - 1; low <= high;) {
        int mid = (low + high) / 2;
        if (signatures[mid].key == key) {
            cif->invoke = (void (*)(void (*)(void), void *, const void *))signatures[mid].invoke;
            return FFI_OK;
        }
        if (signatures[mid].key < key)
            low = mid + 1;
        else
            high = mid - 1;
    }
    return FFI_BAD_ARGTYPE;
}

ffi_status ffi_prep_cif(ffi_cif *cif, ffi_abi abi, unsigned nargs, ffi_type *rtype, ffi_type **types)
{
    return prepare(cif, abi, 0, nargs, nargs, rtype, types);
}

ffi_status ffi_prep_cif_var(ffi_cif *cif, ffi_abi abi, unsigned fixed, unsigned nargs, ffi_type *rtype, ffi_type **types)
{
    return prepare(cif, abi, 1, fixed, nargs, rtype, types);
}

static slot load(ffi_type *type, const void *p)
{
    slot s = {0};
    switch (type->type) {
    case FFI_TYPE_UINT8: s.i = *(const uint8_t *)p; break;
    case FFI_TYPE_SINT8: s.i = *(const int8_t *)p; break;
    case FFI_TYPE_UINT16: s.i = *(const uint16_t *)p; break;
    case FFI_TYPE_SINT16: s.i = *(const int16_t *)p; break;
    default: memcpy(&s, p, type->size); break;
    }
    return s;
}

/* The callee owns structs passed by address, so give it a copy. */
static void *copy(ffi_type *type, const void *value, char **space)
{
    char *p = (char *)ALIGN((uintptr_t)*space, type->alignment ? type->alignment : 1);
    memcpy(p, value, type->size);
    *space = p + type->size;
    return p;
}

void ffi_call(ffi_cif *cif, void (*fn)(void), void *rvalue, void **avalue)
{
    slot args[SIGNATURE_MAX + 1], result = {0};
    size_t room = cif->bytes + 16, used = 0;
    unsigned n = 0;
    for (unsigned i = 0; i < cif->nargs; i++)
        room += cif->arg_types[i]->size + cif->arg_types[i]->alignment;
    char *extra = (char *)ALIGN((uintptr_t)__builtin_alloca(room), 16), *space = extra + cif->bytes;

    if (cif->flags & 1)
        args[n++].i = (int32_t)(rvalue ? rvalue : __builtin_alloca_with_align(cif->rtype->size, 128));
    for (unsigned i = 0; i < cif->nargs; i++) {
        ffi_type *t = unwrap(cif->arg_types[i]);
        if (is_empty(t))
            continue;
        if (i >= cif->nfixedargs) {
            int boxed = t->type == FFI_TYPE_STRUCT;
            unsigned align = boxed || t->alignment < 4 ? 4 : t->alignment;
            used = ALIGN(used, align);
            if (boxed) {
                *(void **)(extra + used) = copy(t, avalue[i], &space);
                used += 4;
            } else if (t->type == FFI_TYPE_LONGDOUBLE) {
                memcpy(extra + used, avalue[i], 16);
                used += 16;
            } else {
                slot s = load(t, avalue[i]);
                size_t size = t->size < 4 ? 4 : t->size;
                memcpy(extra + used, &s, size);
                used += size;
            }
        } else if (t->type == FFI_TYPE_LONGDOUBLE) {
            memcpy(&args[n++], avalue[i], 8);
            memcpy(&args[n++], (char *)avalue[i] + 8, 8);
        } else if (t->type == FFI_TYPE_STRUCT) {
            args[n++].i = (int32_t)copy(t, avalue[i], &space);
        } else {
            args[n++] = load(t, avalue[i]);
        }
    }
    if (cif->flags & 2)
        args[n++].i = (int32_t)extra;
    cif->invoke(fn, &result, args);
    if (rvalue && !(cif->flags & 1) && cif->rtype->type != FFI_TYPE_VOID && !is_empty(cif->rtype)) {
        /* libffi widens small integers to a full register, but not structs. */
        size_t size = cif->rtype->size;
        memcpy(rvalue, &result, cif->rtype->type != FFI_TYPE_STRUCT && size < 4 ? 4 : size);
    }
}

void *ffi_closure_alloc(size_t size, void **code)
{
    return *code = malloc(size);
}

void ffi_closure_free(void *closure)
{
    free(closure);
}

ffi_status ffi_prep_closure_loc(ffi_closure *closure, ffi_cif *cif, void (*fun)(ffi_cif *, void *, void **, void *),
                                void *data, void *code)
{
    (void)closure, (void)cif, (void)fun, (void)data, (void)code;
    return FFI_BAD_ABI;
}

"""Print one C call wrapper per supported signature: i32, i64, f32 and f64 arguments."""
from itertools import product

TYPES = ["void", "int32_t", "int64_t", "float", "double"]
FIELDS = " ilfd"


def shapes():
    for n in range(5):
        yield from product((1, 2, 3, 4), repeat=n)
    yield from product((1, 2, 4), repeat=5)
    for n in (6, 7, 8):
        yield from product((1, 4), repeat=n)
    # Long argument lists are almost always pointers and integers, sometimes with one 64-bit value.
    for n in range(6, 17):
        yield (1,) * n
        for i in range(n):
            yield (1,) * i + (2,) + (1,) * (n - i - 1)


rows = {}
for shape in shapes():
    for ret in range(5):
        key = 0
        for digit in (*shape, ret):
            key = key * 5 + digit
        types = ", ".join(TYPES[k] for k in shape) or "void"
        args = ", ".join(f"a[{i}].{FIELDS[k]}" for i, k in enumerate(shape))
        store = f"r->{FIELDS[ret]} = " if ret else ""
        rows[key] = f"static void c{key}(void (*f)(void), slot *r, const slot *a)" \
                    f" {{ {store}(({TYPES[ret]} (*)({types}))f)({args}); }}"
print(*rows.values(), sep="\n")
print("static const struct { uint64_t key; void (*invoke)(void (*)(void), slot *, const slot *); } signatures[] = {")
for key in sorted(rows):
    print(f"    {{{key}ull, c{key}}},")
print(f"}};\n#define SIGNATURES {len(rows)}\n#define SIGNATURE_MAX 16")

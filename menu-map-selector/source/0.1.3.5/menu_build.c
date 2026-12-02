#include <stdint.h>
#include <stddef.h>

#define MSABI __attribute__((ms_abi))
typedef uint64_t U64;
typedef struct { U64 capacity; char *data; U64 length; } NativeString;
typedef struct { U64 tag; U64 index; U64 reserved; } NativeAction;
typedef struct { NativeString title; NativeAction action; NativeString description; } MenuEntry;
typedef struct { U64 capacity; MenuEntry *data; U64 length; } MenuVector;
typedef struct {
    NativeString path;
    U64 source_and_padding;
    NativeString title;
    NativeString slug;
} MapEntry;
typedef struct { U64 capacity; MapEntry *data; U64 length; } MapCatalog;
typedef void *(MSABI *AllocateFn)(void *, uint32_t, U64);
typedef void *(MSABI *CopyFn)(void *, const void *, U64);

_Static_assert(sizeof(NativeString) == 24, "String layout");
_Static_assert(sizeof(MenuEntry) == 72, "Menu-entry layout");
_Static_assert(sizeof(MapEntry) == 80, "Map-entry layout");
_Static_assert(offsetof(MenuEntry, action) == 24, "Action offset");
_Static_assert(offsetof(MenuEntry, description) == 48, "Description offset");
_Static_assert(offsetof(MapEntry, title) == 32, "Catalog title offset");

static __attribute__((always_inline)) inline NativeString clone_string(
    AllocateFn allocate, CopyFn copy, const char *source, U64 length
) {
    NativeString result;
    result.capacity = length;
    result.length = length;
    result.data = (char *)(uintptr_t)1;
    if (length) {
        result.data = allocate(NULL, 0, length);
        if (!result.data) __builtin_trap();
        copy(result.data, source, length);
    }
    return result;
}

/* The game's allocator owns every returned string and the returned vector. */
void MSABI menu_build(
    MenuVector *output, const MapCatalog *catalog, AllocateFn allocate, CopyFn copy
) {
    static const char description[] = "Choose difficulty next";
    static const char back[] = "BACK";
    static const char back_description[] = "Return to the main menu";
    static const char unnamed[] = "Unnamed map";
    U64 count = catalog ? catalog->length : 0;
    if (count > 4096 || (count && !catalog->data)) __builtin_trap();
    U64 rows = count + 1;
    MenuEntry *entries = allocate(NULL, 0, rows * sizeof(MenuEntry));
    if (!entries) __builtin_trap();
    for (U64 i = 0; i < count; i++) {
        const NativeString *name = &catalog->data[i].title;
        const char *text = name->length ? name->data : unnamed;
        U64 length = name->length ? name->length : sizeof(unnamed) - 1;
        entries[i].title = clone_string(allocate, copy, text, length);
        entries[i].action.tag = 20;
        entries[i].action.index = i;
        entries[i].action.reserved = 0;
        entries[i].description = clone_string(allocate, copy, description, sizeof(description) - 1);
    }
    entries[count].title = clone_string(allocate, copy, back, sizeof(back) - 1);
    entries[count].action.tag = 25;
    entries[count].action.index = 0;
    entries[count].action.reserved = 0;
    entries[count].description = clone_string(allocate, copy, back_description, sizeof(back_description) - 1);
    output->capacity = rows;
    output->data = entries;
    output->length = rows;
}

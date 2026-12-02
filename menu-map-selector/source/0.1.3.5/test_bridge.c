#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define MSABI __attribute__((ms_abi))
typedef struct { uint64_t capacity; void *data; uint64_t length; } Str;
typedef struct { Str title; uint64_t action[3]; Str description; } Row;
typedef struct { uint64_t capacity; Row *data; uint64_t length; } Vec;
static uint64_t live_allocations;
void *MSABI test_allocate(void *ignored, uint32_t flags, uint64_t size) {
    (void)ignored; (void)flags;
    void *p=malloc(size ? size : 1);
    if (!p) abort();
    live_allocations++;
    return p;
}
void *MSABI test_copy(void *destination, const void *source, uint64_t length) {
    return memcpy(destination,source,length);
}
int MSABI test_compare(const void *left, const void *right, uint64_t length) {
    return memcmp(left,right,length);
}
void *allocation_address(void) { return (void *)test_allocate; }
void *copy_address(void) { return (void *)test_copy; }
void *compare_address(void) { return (void *)test_compare; }
uint64_t allocations_live(void) { return live_allocations; }
void release_string(Str *value) {
    if(value->capacity) { free(value->data); live_allocations--; }
    value->capacity=value->length=0; value->data=NULL;
}
void release_rows(Vec *rows) {
    for(uint64_t i=0;i<rows->length;i++) {
        if(rows->data[i].title.capacity) { free(rows->data[i].title.data); live_allocations--; }
        if(rows->data[i].description.capacity) { free(rows->data[i].description.data); live_allocations--; }
    }
    if(rows->capacity) { free(rows->data); live_allocations--; }
    rows->capacity=rows->length=0; rows->data=NULL;
}
typedef void *(MSABI *Alloc)(void*,uint32_t,uint64_t);
typedef void *(MSABI *Copy)(void*,const void*,uint64_t);
typedef void (MSABI *Build)(Vec*,const void*,Alloc,Copy);
void drive_builder(void *address, Vec *output, const void *catalog) {
    ((Build)address)(output,catalog,test_allocate,test_copy);
}

static uint8_t occupied_slot, prepare_ok=1, queried_slot;
static uint64_t queries, preparations;
static void *queried_slots, *prepared_slots;
void configure_slots(uint8_t occupied, uint8_t prepare_success) {
    occupied_slot=occupied; prepare_ok=prepare_success;
    queries=preparations=0; queried_slot=0;
    queried_slots=prepared_slots=NULL;
}
uint8_t MSABI test_query_slot(void *slots, uint8_t slot) {
    queries++; queried_slots=slots; queried_slot=slot;
    return occupied_slot;
}
void MSABI test_prepare_slot(Str *out, void *slots) {
    preparations++; prepared_slots=slots;
    if(prepare_ok) {
        out->capacity=UINT64_C(0x8000000000000000);
        out->data=NULL; out->length=0;
    } else {
        static const char message[]="slot preparation failed";
        out->capacity=out->length=sizeof(message)-1;
        out->data=test_allocate(NULL,0,out->length);
        memcpy(out->data,message,out->length);
    }
}
void *MSABI test_get_heap(void) { return (void *)(uintptr_t)1; }
int MSABI test_heap_free(void *heap, uint32_t flags, void *pointer) {
    (void)heap; (void)flags;
    if(pointer) { free(pointer); live_allocations--; }
    return 1;
}
void *heap_get_address(void) { return (void *)test_get_heap; }
void *heap_free_address(void) { return (void *)test_heap_free; }
void *slot_query_address(void) { return (void *)test_query_slot; }
void *slot_prepare_address(void) { return (void *)test_prepare_slot; }
uint64_t query_count(void) { return queries; }
uint64_t prepare_count(void) { return preparations; }
uint64_t last_query_slot(void) { return queried_slot; }
void *last_query_slots(void) { return queried_slots; }
void *last_prepare_slots(void) { return prepared_slots; }
typedef void (MSABI *Request)(void *,void *,void *,const void *,uint64_t,uint8_t);
void drive_request(void *entry, void *out, void *state, void *slots,
                   const void *maps, uint64_t count, uint8_t slot) {
    ((Request)entry)(out,state,slots,maps,count,slot);
}
typedef void (MSABI *Action)(void *,void *);
void drive_action(void *entry, void *out, void *context) {
    ((Action)entry)(out,context);
}

typedef struct { Str path; uint8_t source; uint8_t padding[7]; } MapPath;
void MSABI test_path_push(MapPath *value, const char *suffix, uint64_t length) {
    uint64_t root_length=value->path.length;
    char *data=test_allocate(NULL,0,root_length+1+length);
    memcpy(data,value->path.data,root_length);
    data[root_length]='\\';
    memcpy(data+root_length+1,suffix,length);
    release_string(&value->path);
    value->path.capacity=value->path.length=root_length+1+length;
    value->path.data=data;
}
void *path_push_address(void) { return (void *)test_path_push; }

/* File services for the saved-game routing audit. The caller, canonical-map
 * recognizer, whitespace/slug normalization and manifest destructor stay native.
 * Only file I/O and the parsed ZIP/JSON result are fixture-backed. */
static const char *fixture_slug, *fixture_title;
static uint64_t fixture_slug_length, fixture_title_length;
static uint8_t fixture_parse_ok=1, fixture_exists=1;
static uint64_t metadata_calls, manifest_calls, exists_calls;
void configure_resume(const char *slug, uint64_t slug_length,
                      const char *title, uint64_t title_length,
                      uint8_t parse_ok, uint8_t exists) {
    fixture_slug=slug; fixture_slug_length=slug_length;
    fixture_title=title; fixture_title_length=title_length;
    fixture_parse_ok=parse_ok; fixture_exists=exists;
    metadata_calls=manifest_calls=exists_calls=0;
}
void MSABI test_file_metadata(void *out, const char *path, uint64_t length) {
    (void)path; (void)length;
    metadata_calls++;
    memset(out,0,0x58);
}
void MSABI test_manifest(void *out, void *file) {
    (void)file;
    manifest_calls++;
    memset(out,0,0x188);
    if(!fixture_parse_ok) {
        *(uint64_t *)out=UINT64_C(0x8000000000000000);
        return;
    }
    Str *slug=(Str *)((char *)out+0x30);
    Str *title=(Str *)((char *)out+0x48);
    /* Borrow fixture bytes: the real destructor must not release these. */
    slug->data=(void *)fixture_slug; slug->length=fixture_slug_length;
    title->data=(void *)fixture_title; title->length=fixture_title_length;
}
uint8_t MSABI test_file_exists(const char *path, uint64_t length) {
    (void)path; (void)length;
    exists_calls++;
    return fixture_exists;
}
void MSABI test_format_error(Str *out, const void *format, const void *args) {
    (void)format; (void)args;
    static const char message[]="save request error";
    out->capacity=out->length=sizeof(message)-1;
    out->data=test_allocate(NULL,0,out->length);
    memcpy(out->data,message,out->length);
}
void *metadata_address(void) { return (void *)test_file_metadata; }
void *manifest_address(void) { return (void *)test_manifest; }
void *exists_address(void) { return (void *)test_file_exists; }
void *format_error_address(void) { return (void *)test_format_error; }
uint64_t metadata_count(void) { return metadata_calls; }
uint64_t manifest_count(void) { return manifest_calls; }
uint64_t exists_count(void) { return exists_calls; }
typedef uint8_t (MSABI *Predicate)(const char *, uint64_t);
uint8_t drive_predicate(void *entry, const char *path, uint64_t length) {
    return ((Predicate)entry)(path,length);
}

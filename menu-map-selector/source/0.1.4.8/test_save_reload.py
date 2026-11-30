"""Execute native saved-game request routing and canonical-map recognition.

The Windows file services and parsed ZIP/JSON manifest are fixtures. The full
request function, B-tree lookup, identity normalization, canonical redirect,
path cloning, existence/error branch and destructors are original CPU code.
This does not create a save or deserialize a world.
"""
import ctypes as C
import json
import struct
import test_native_audit as a

t=a.t
bridge=t.bridge
for name in ('metadata_address','manifest_address','exists_address','format_error_address'):
    getattr(bridge,name).restype=C.c_void_p
for name in ('metadata_count','manifest_count','exists_count'):
    getattr(bridge,name).restype=C.c_uint64
bridge.configure_resume.argtypes=[C.c_char_p,C.c_uint64,C.c_char_p,C.c_uint64,C.c_uint8,C.c_uint8]
bridge.drive_predicate.argtypes=[C.c_void_p,C.c_char_p,C.c_uint64]
bridge.drive_predicate.restype=C.c_uint8
bridge.drive_world_path.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p]
bridge.drive_world_path.restype=C.c_uint64

CUSTOM=b'C:\\Steam Games\\Groundwork Simulator\\assets\\maps\\Titan Canyon-\xe5\xb1\xb1\xe8\xb0\xb7.groundwork-simulator-map'
CAMPAIGN=b'C:\\Steam Games\\Groundwork Simulator\\assets\\maps\\main-map.groundwork-simulator-map'

def test_reload(bias):
    mapped=[]
    def map_page(address):
        page=address&-4096
        if page in mapped:return
        offset=t.file_offset(page-bias)
        assert t.libc.mmap(page,4096,7,0x100022,-1,0)==page
        mapped.append(page)
        C.memmove(page,t.image[offset:offset+4096],4096)
    def install(address,data):
        for page in range(address&-4096,((address+len(data)-1)&-4096)+4096,4096):map_page(page)
        C.memmove(address,data,len(data))
    def callback(address,target):install(address,b'\x48\xb8'+struct.pack('<Q',target)+b'\xff\xe0')
    try:
        for name,rva,vs,raw,rawsize in t.sections:
            if name in ('.gwmap','.gwstate'):install(t.base+rva+bias,t.image[raw:raw+rawsize])
        for start,end in ((0x144aa9710,0x144aaa0c5),(0x144aa8260,0x144aa8415),
                          (0x144aa93a0,0x144aa96bb),(0x14035da60,0x14035dcd9),
                          (0x1457c2df0,0x1457c2fa2),(0x145784190,0x145784354),
                          (0x144aaa590,0x144aaa6d1),(0x148ede6b0,0x148ede6ec),
                          (0x144ab33d0,0x144ab358a),(0x1460f3170,0x1460f32d6),
                          (0x1430f31e0,0x1430f345a),(0x143f417a0,0x143f41920)):
            for page in range(start&-4096,((end-1)&-4096)+4096,4096):map_page(page+bias)
        for address in (0x14a0c5be8,0x149da1eaf,0x14a1037cd,0x14a03bd97):map_page(address+bias)
        for address,target in ((0x1497f9c00,bridge.heap_get_address()),
                               (0x1497f9be8,bridge.allocation_address()),
                               (0x1497f9bf8,bridge.heap_free_address())):
            install(address+bias,struct.pack('<Q',target))
        for address,target in ((0x1493f7900,bridge.copy_address()),
                               (0x144d5dc60,bridge.slot_query_address()),
                               (0x144d61f40,bridge.slot_prepare_address()),
                               (0x148eda3e0,bridge.metadata_address()),
                               (0x144e04c20,bridge.manifest_address()),
                               (0x148eca1e0,bridge.exists_address()),
                               (0x140078540,bridge.format_error_address())):
            callback(address+bias,target)
        # Successful file-open fixture: Rust returns success in RAX and handle
        # in RDX. Actual ZIP/JSON parser entry above supplies its result fixture.
        install(0x148ecbe60+bias,bytes.fromhex('31c0ba01000000c3'))
        install(0x1456b5740+bias,b'\xc3') # empty fixture parser error drop
        install(0x143f41920+bias,bytes.fromhex('31c0c3')) # stop before world setup
        def configure(slug,title=b'Titan Canyon',parse_ok=1,exists=1):
            bridge.configure_resume(slug,len(slug),title,len(title),parse_ok,exists)
        # Execute the real recognizer and both normalization helpers; do not
        # replace its true/false result with a Python predicate.
        actual_manifest=json.loads((t.ROOT/'titan-v036-manifest.json').read_text())
        actual_slug=actual_manifest['slug'].encode()
        actual_title=actual_manifest['name'].encode()
        assert actual_slug==b'titan-canyon-v036'
        identities=[(actual_slug,actual_title,0),
                    (b'main-map-v2',b'Titan Canyon',1),
                    (b'main-map',b'Titan Canyon',1),
                    (b' Main MAP V2 ',b'Titan Canyon',1),
                    (b'main-map-v20',b'Titan Canyon',0),
                    (b'',b'Main Map V2',1),(b' \t ',b'Titan Canyon',0),
                    (b'setaname-titan-canyon-v036',b'Main Map V2',0)]
        for slug,title,expected in identities:
            configure(slug,title)
            assert bridge.drive_predicate(0x144aa8260+bias,CUSTOM,len(CUSTOM))==expected,(slug,title)
            assert bridge.allocations_live()==0
        catalog,keep=t.make_catalog([b'Titan Canyon',b'Spruce Valley'])
        for i,path in enumerate((CUSTOM,CAMPAIGN)):
            buf=C.create_string_buffer(path);keep[1].append(buf)
            catalog.data[i].path=t.Str(len(path),C.addressof(buf),len(path))
            catalog.data[i].source=i
        state=C.create_string_buffer(0xa0)
        slots=C.create_string_buffer(0xc0)
        node=C.create_string_buffer(0x700)
        saved=C.create_string_buffer(CUSTOM)
        C.c_uint64.from_buffer(slots,0x58).value=a.NONE
        C.c_uint64.from_buffer(slots,0x90).value=C.addressof(node)
        C.c_uint16.from_buffer(node,0x5e2).value=1
        C.memmove(C.addressof(node)+8,C.byref(t.Str(len(CUSTOM),C.addressof(saved),len(CUSTOM))),24)
        def through_world(out,expected,slot):
            # Transfer ownership through the same native deferred command and
            # resource-clone path used by New Game. The save-mode byte is zero.
            queue_bytes=C.create_string_buffer(4096)
            queue=(C.c_uint64*3)(4096,C.addressof(queue_bytes),0)
            commands=C.create_string_buffer(0x20)
            C.c_uint64.from_buffer(commands,0x10).value=C.addressof(queue)
            context=C.create_string_buffer(0x70)
            for offset in (0,0x18,0x30):C.c_uint64.from_buffer(context,offset).value=a.NONE
            selected_slot=C.c_uint8(slot);mode=C.c_uint8(0)
            next_state=C.create_string_buffer(16);tick=C.c_uint32(0)
            next_res=t.Res(C.addressof(next_state),0,C.addressof(tick),23,31)
            for offset,value in ((0x50,C.addressof(commands)),(0x58,C.addressof(selected_slot)),
                                 (0x60,C.addressof(mode)),(0x68,C.addressof(next_res))):
                C.c_uint64.from_buffer(context,offset).value=value
            bridge.drive_action(0x144ab33d0+bias,C.addressof(context),C.byref(out))
            assert queue[2]==128 and tick.value==31
            assert C.c_uint64.from_buffer(queue_bytes).value==0x14537d630+bias
            queued=t.Str.from_buffer(queue_bytes,8)
            assert t.row_text(queued)==expected[1]
            frame=C.create_string_buffer(0x300)
            assert C.addressof(frame)%16==0
            bridge.drive_action(0x1430f31e0+bias,C.addressof(frame)+0x30,C.addressof(queue_bytes)+8)
            bridge.release_string(C.byref(queued))
            assert frame[0xa0]==b'\x00' and frame[0xa1]==bytes([slot])
            preserved=frame.raw[0x50:0xa8]
            abi=(C.c_uint64*1)()
            assert bridge.drive_world_path(0x143f417a0+bias,C.addressof(frame),None,abi)==0
            final=t.Str.from_buffer(frame,0x30)
            assert ('path',t.row_text(final),frame[0x48][0])==expected
            assert frame.raw[0x50:0xa8]==preserved and abi[0]==0
            bridge.release_string(C.byref(final))
        def request(slug,source=0,count=2,exists=1,parse_ok=1,slot=3,title=b'Titan Canyon'):
            node[0x5e4]=slot;node[0x20]=source
            bridge.configure_slots(1,1)
            configure(slug,title,parse_ok,exists)
            out=a.Request()
            bridge.drive_request(0x144aa9710+bias,C.byref(out),C.addressof(state),C.addressof(slots),
                                 C.cast(catalog.data,C.c_void_p).value,count,slot)
            if out.capacity==a.ERROR:
                error=t.Str.from_address(C.addressof(out)+8)
                result=('error',t.row_text(error))
                bridge.release_string(C.byref(error))
            else:
                assert out.capacity!=a.NONE
                result=('path',t.row_text(out),out.source)
                through_world(out,result,slot)
            assert bridge.allocations_live()==0
            assert bridge.prepare_count()==0
            assert bridge.metadata_count()==bridge.manifest_count()==bridge.exists_count()==1
            return result
        for source in (0,1):
            for slot in (1,3,10):
                assert request(actual_slug,source,slot=slot,title=actual_title)==('path',CUSTOM,source)
                assert request(b'main-map-v2',source,slot=slot)==('path',CAMPAIGN,1)
                assert request(b'main-map',source,slot=slot)==('path',CAMPAIGN,1)
                assert request(b'main-map-v2',source,count=1,slot=slot)==('path',CUSTOM,source)
                assert request(b'main-map-v2',source,count=0,slot=slot)==('path',CUSTOM,source)
                assert request(b'main-map-v2',source,parse_ok=0,slot=slot)==('path',CUSTOM,source)
                assert request(actual_slug,source,exists=0,slot=slot)[0]=='error'
        print(f'PASS bias={bias:#x}: actual Titan v0.36 manifest identity retains saved path/source through request -> handoff -> queue -> clone -> world consumer; canonical identities (including normalized/name fallback) redirect to installed campaign; absent campaign and parse failure retain saved path; nonexistent final path errors; native B-tree lookup, recognizer, normalization, clone/free and epilogue, no leaks')
    finally:
        for page in reversed(mapped):assert t.libc.munmap(page,4096)==0

if __name__=='__main__':
    for bias in (0,0x20000000):test_reload(bias)

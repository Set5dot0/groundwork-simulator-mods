"""Trace native menu request -> handoff -> queue -> clone -> world-path consumer.

Save services, Windows heap imports, parent lookup and PathBuf.push are test
callbacks. The actual selected-path replacement instructions execute. This
stops before the remaining world setup and map deserialization.
"""
import ctypes as C
import struct
import test_native_audit as a

t=a.t
bridge=t.bridge
bridge.path_push_address.restype=C.c_void_p
bridge.drive_world_path.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p]
bridge.drive_world_path.restype=C.c_uint64

ROOT_PATH=b'C:\\Steam Games\\Groundwork Simulator\\assets'
DEFAULT_PATH=ROOT_PATH+b'\\maps/main-map.groundwork-simulator-map'

def test_world_loader(bias):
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
        for start,end in ((0x144700e30,0x1447017e5),(0x14470a640,0x14470a7fa),
                          (0x1459abe60,0x1459abfc6),(0x1430c8c50,0x1430c8eca),
                          (0x143bd9fe0,0x143bda160),(0x148392770,0x1483927ac)):
            for page in range(start&-4096,((end-1)&-4096)+4096,4096):map_page(page+bias)
        map_page(0x1493e14e7+bias)
        for address,target in ((0x148c5bbb8,bridge.heap_get_address()),
                               (0x148c5bba0,bridge.allocation_address()),
                               (0x148c5bbb0,bridge.heap_free_address())):
            install(address+bias,struct.pack('<Q',target))
        callback(0x1488a87e0+bias,bridge.copy_address())
        callback(0x144936a20+bias,bridge.slot_query_address())
        callback(0x14493afd0+bias,bridge.slot_prepare_address())
        callback(0x1483899b0+bias,bridge.path_push_address())
        root=C.create_string_buffer(ROOT_PATH)
        # Rust Option<&Path> returns pointer/length in RAX/RDX here.
        install(0x14837e180+bias,b'\x48\xb8'+struct.pack('<Q',C.addressof(root))+
                b'\xba'+struct.pack('<I',len(ROOT_PATH))+b'\xc3')
        install(0x143bda160+bias,bytes.fromhex('31c0c3'))
        catalog,keep=t.make_catalog(a.NAMES)
        paths=[]
        for i in range(len(a.NAMES)):
            leaf=b'main-map' if i==3 else f'custom-{i}'.encode()
            if i==7:leaf+='-\u5c71\u8c37'.encode()
            path=ROOT_PATH+b'\\maps\\'+leaf+b'.groundwork-simulator-map'
            paths.append(path)
            data=C.create_string_buffer(path);keep[1].append(data)
            catalog.data[i].path=t.Str(len(path),C.addressof(data),len(path))
        slots=C.create_string_buffer(0xc0)
        C.c_uint64.from_buffer(slots,0x58).value=a.NONE
        state=C.create_string_buffer(0xa0)
        state[0x8b]=1
        C.c_uint64.from_buffer(state).value=1
        config=C.create_string_buffer(0x60)
        C.c_uint64.from_buffer(config,0x48).value=C.addressof(root)
        C.c_uint64.from_buffer(config,0x50).value=len(ROOT_PATH)
        results=[]
        def run(index,source,empty=False,missing_config=False):
            before=C.string_at(C.byref(catalog),24)
            C.c_uint64.from_buffer(state,8).value=index
            catalog.data[index].source=source
            old=catalog.data[index].path
            original=t.Str(old.capacity,old.data,old.length)
            if empty:catalog.data[index].path=t.Str(0,1,0)
            bridge.configure_slots(0,1)
            request=a.Request()
            bridge.drive_request(0x144700e30+bias,C.byref(request),C.addressof(state),C.addressof(slots),
                                 C.cast(catalog.data,C.c_void_p).value,len(paths),3)
            assert request.capacity not in (a.NONE,a.ERROR)
            expected=b'' if empty else paths[index]
            assert t.row_text(request)==expected and request.source==source
            catalog.data[index].path=original
            queue_bytes=C.create_string_buffer(4096)
            queue=(C.c_uint64*3)(4096,C.addressof(queue_bytes),0)
            commands=C.create_string_buffer(0x20)
            C.c_uint64.from_buffer(commands,0x10).value=C.addressof(queue)
            context=C.create_string_buffer(0x70)
            for offset in (0,0x18,0x30):C.c_uint64.from_buffer(context,offset).value=a.NONE
            slot=C.c_uint8(3);mode=C.c_uint8(1)
            next_state=C.create_string_buffer(16);tick=C.c_uint32(0)
            next_res=t.Res(C.addressof(next_state),0,C.addressof(tick),23,31)
            for offset,value in ((0x50,C.addressof(commands)),(0x58,C.addressof(slot)),
                                 (0x60,C.addressof(mode)),(0x68,C.addressof(next_res))):
                C.c_uint64.from_buffer(context,offset).value=value
            bridge.drive_action(0x14470a640+bias,C.addressof(context),C.byref(request))
            assert queue[2]==128
            assert C.c_uint64.from_buffer(queue_bytes).value==0x1450523f0+bias
            queued_path=t.Str.from_buffer(queue_bytes,8)
            assert t.row_text(queued_path)==expected and queue_bytes[8+24]==bytes([source])
            assert tick.value==31 and C.c_uint32.from_buffer(next_state).value==1
            frame=C.create_string_buffer(0x300)
            assert C.addressof(frame)%16==0
            # The actual world consumer clones this exact queued resource into
            # [RBP+0x30] before reaching the path-replacement block.
            bridge.drive_action(0x1430c8c50+bias,C.addressof(frame)+0x30,C.addressof(queue_bytes)+8)
            cloned=t.Str.from_buffer(frame,0x30)
            assert t.row_text(cloned)==expected and frame[0x48]==bytes([source])
            other_request_fields=frame.raw[0x50:0xa8]
            bridge.release_string(C.byref(queued_path))
            abi=(C.c_uint64*1)()
            root_ptr=0 if missing_config else C.addressof(config)
            status=bridge.drive_world_path(0x143bd9fe0+bias,C.addressof(frame),root_ptr,abi)
            assert status==0
            final=t.Str.from_buffer(frame,0x30)
            value=t.row_text(final);final_source=frame[0x48][0]
            assert frame.raw[0x50:0xa8]==other_request_fields
            if t.legacy_world or empty:
                assert value==DEFAULT_PATH and final_source==0
            else:
                assert value==expected and final_source==source
                assert abi[0]==root_ptr
            bridge.release_string(C.byref(final))
            assert bridge.allocations_live()==0
            assert C.string_at(C.byref(catalog),24)==before
            return value,final_source
        for index in range(len(paths)):
            for source in (0,1):results.append(run(index,source))
        if t.legacy_world:
            assert len(set(results))==1
            print(f'REPRODUCED bias={bias:#x}: v0.2.5 keeps all 13 selections through request/handoff/queue/clone, then the actual world consumer replaces every path/source with {DEFAULT_PATH!r}, source 0')
        else:
            run(0,1,empty=True)
            run(2,1,missing_config=True)
            print(f'PASS bias={bias:#x}: all 13 map paths and both sources survive native request -> handoff -> command queue -> resource clone -> actual world-path consumer; empty-path campaign fallback retained, selected paths need no campaign root; no allocation leaks')
    finally:
        for page in reversed(mapped):assert t.libc.munmap(page,4096)==0

if __name__=='__main__':
    for bias in (0,0x20000000):test_world_loader(bias)

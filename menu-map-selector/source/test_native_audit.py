"""Run complete menu-action and new-game-request functions with mocked services.

The original Rust entry/prologue/dispatch/return paths execute. Save-slot and
Windows heap imports are test callbacks; no game saves or map files are opened.
"""
import ctypes as C
import struct
import test_native_patch as t

bridge=t.bridge
for name in ('heap_get_address','heap_free_address','slot_query_address','slot_prepare_address','compare_address',
             'last_query_slots','last_prepare_slots'):
    getattr(bridge,name).restype=C.c_void_p
for name in ('query_count','prepare_count','last_query_slot'):
    getattr(bridge,name).restype=C.c_uint64
bridge.configure_slots.argtypes=[C.c_uint8,C.c_uint8]
bridge.drive_request.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint64,C.c_uint8]
bridge.drive_action.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p]
bridge.drive_cli_check.argtypes=[C.c_void_p,C.c_uint64,C.c_void_p]
bridge.drive_cli_check.restype=C.c_uint64

class Request(C.Structure):
    _fields_=[('capacity',C.c_uint64),('data',C.c_void_p),('length',C.c_uint64),
              ('source',C.c_uint8),('padding',C.c_uint8*7)]

NONE=1<<63
ERROR=NONE+1
NAMES=[b'Alpine Valley 4K',b'DIGGING PHYSICS HILL',b'DOZER TEST BENCH',b'Spruce Valley',
       b'MUD+ TEST RANGE',b'SHAKER YARD',b'Texture Blend Test',b'Titan Canyon v0.06',
       b'Tree Test',b'TROMMEL TEST BENCH',b'VEHICLE LIGHTING YARD',b'vehicle test',b'X75F TEST YARD']

def test_audit(bias):
    mapped=[]
    def map_page(va):
        page=va&-4096
        if page in mapped:return
        off=t.file_offset(page-bias)
        assert t.libc.mmap(page,4096,7,0x100022,-1,0)==page
        mapped.append(page)
        C.memmove(page,t.image[off:off+4096],4096)
    def install(va,data):
        for page in range(va&-4096,((va+len(data)-1)&-4096)+4096,4096):map_page(page)
        C.memmove(va,data,len(data))
    def callback(va,target):install(va,b'\x48\xb8'+struct.pack('<Q',target)+b'\xff\xe0')
    try:
        for start,end in ((0x144700e30,0x1447017e5),(0x1447084b0,0x14470a2aa),
                          (0x143a99000,0x143a9c906),
                          (0x148392770,0x1483927ac),(0x14497ab70,0x14497af20),
                          (0x148c5ae80,0x148c5aeb6)):
            for page in range(start&-4096,((end-1)&-4096)+4096,4096):map_page(page+bias)
        for va in (0x1494d8370,0x1493e5c71,0x149419697):map_page(va+bias)
        # Exercise the actual game allocator shim, including its GetProcessHeap
        # call and HeapAlloc tail call, rather than replacing that wrapper.
        for va,target in ((0x148c5bbb8,bridge.heap_get_address()),
                          (0x148c5bba0,bridge.allocation_address()),
                          (0x148c5bbb0,bridge.heap_free_address())):
            install(va+bias,struct.pack('<Q',target))
        callback(0x1488a87e0+bias,bridge.copy_address())
        callback(0x1488a87ec+bias,bridge.compare_address())
        callback(0x144936a20+bias,bridge.slot_query_address())
        callback(0x14493afd0+bias,bridge.slot_prepare_address())
        install(0x1488a7a80+bias,b'\xc3')  # stack probe, preserving RAX
        # Observe parser branch destinations and the original TEST zero flag.
        install(0x14497adb1+bias,bytes.fromhex('0f94c00fb6c0c3'))
        install(0x14497abd0+bias,bytes.fromhex('b802000000c3'))
        install(0x14497ac5e+bias,bytes.fromhex('b803000000c3'))
        for value in (b'map',b'MAP',b'mad',b'm',b'maps',b'no-menu',b''):
            buf=C.create_string_buffer(value)
            status=bridge.drive_cli_check(0x14497ac58+bias,len(value),C.addressof(buf))
            expected=2 if value==b'map' else 1 if not value else 0
            if t.legacy_launch and not value:
                assert status==0
            else:assert status==expected,(value,status,expected)
        assert bridge.drive_cli_check(0x14497ac58+bias,(1<<64)-1,None)==3
        catalog,keep=t.make_catalog(NAMES)
        paths=[]
        for i in range(len(NAMES)):
            leaf=b'main-map' if i==3 else f'custom-{i}'.encode()
            if i==7:leaf+='-\u5c71\u8c37'.encode()
            path=b'C:\\Steam Games\\Groundwork Simulator\\assets\\maps\\'+leaf+b'.groundwork-simulator-map'
            paths.append(path)
            buf=C.create_string_buffer(path);keep[1].append(buf)
            catalog.data[i].path=t.Str(len(path),C.addressof(buf),len(path))
            catalog.data[i].source=i%2
        state=C.create_string_buffer(0xa0)
        slots=C.create_string_buffer(0xc0)
        C.c_uint64.from_buffer(slots,0x58).value=NONE  # ready save-slot snapshot
        def set_index(index):
            C.memset(C.addressof(state),0,C.sizeof(state))
            C.c_uint64.from_buffer(state).value=1
            C.c_uint64.from_buffer(state,8).value=index
            state[0x8b]=1
        def request(index,slot=3,count=None,data=None,reset=True,occupied=0,prepare_ok=1):
            if reset:set_index(index)
            bridge.configure_slots(occupied,prepare_ok)
            out=Request()
            bridge.drive_request(0x144700e30+bias,C.byref(out),C.addressof(state),C.addressof(slots),
                                 C.cast(catalog.data,C.c_void_p).value if data is None else data,
                                 len(NAMES) if count is None else count,slot)
            if out.capacity==ERROR:
                error=t.Str.from_address(C.addressof(out)+8)
                result=('error',t.row_text(error))
                bridge.release_string(C.byref(error))
            elif out.capacity==NONE:result=('pending',None)
            else:
                result=('path',t.row_text(out),out.source)
                bridge.release_string(C.cast(C.byref(out),C.POINTER(t.Str)))
            assert bridge.allocations_live()==0
            return result
        if t.legacy_launch:
            assert request(0)==('path',paths[3],1)
            assert request(1)==('error',b'that map slot is empty')
            print(f'REPRODUCED bias={bias:#x}: v0.2.4 launches main-map-v2 for row 0, rejects row 1, and loses TEST flags for an empty CLI argument')
            return
        # Continue beyond cloning through the real native Text component update
        # and equality/free paths. Stop only at the outer Bevy query iterator.
        install(0x143a99d22+bias,bytes.fromhex('31c0c3'))
        label_frame=C.create_string_buffer(0x300)
        assert C.addressof(label_frame)%16==0
        text_component=t.Str(0,1,0)
        label_tick=C.c_uint32(0)
        for offset,value in ((0x10,C.addressof(catalog)),(0x1c0,0x5555666677778888),
                             (0x1c8,C.addressof(text_component)),(0xa8,C.addressof(label_tick))):
            C.c_uint64.from_buffer(label_frame,offset).value=value
        C.c_uint32.from_buffer(label_frame,0x1ac).value=31
        label_abi=(C.c_uint64*2)()
        def refresh(index):
            item=C.c_uint64(index)
            assert bridge.drive_map_label(0x143a9a5f2+bias,C.addressof(label_frame),C.byref(item),label_abi)==0
            assert list(label_abi)==[0x5555666677778888,23]
        for i,name in enumerate(NAMES):
            label_tick.value=0
            refresh(i)
            assert t.row_text(text_component)==name and label_tick.value==31
            original_pointer=text_component.data
            label_tick.value=0
            refresh(i)
            assert text_component.data==original_pointer and label_tick.value==0
            assert bridge.allocations_live()==1
        utf8='\u5c71\u8c37'.encode()
        utf8_buffer=C.create_string_buffer(utf8)
        saved=catalog.data[7].title
        saved_copy=t.Str(saved.capacity,saved.data,saved.length)
        catalog.data[7].title=t.Str(len(utf8),C.addressof(utf8_buffer),len(utf8))
        refresh(7)
        assert t.row_text(text_component)==utf8
        catalog.data[7].title=t.Str(0,1,0)
        refresh(7)
        assert t.row_text(text_component)==b'' and bridge.allocations_live()==0
        catalog.data[7].title=saved_copy
        bridge.release_string(C.byref(text_component))
        assert bridge.allocations_live()==0
        for i,path in enumerate(paths):
            for slot in (0,3,7,255):
                assert request(i,slot)==('path',path,i%2),(i,slot)
                assert bridge.query_count()==bridge.prepare_count()==1
                assert bridge.last_query_slot()==slot
                assert bridge.last_query_slots()==bridge.last_prepare_slots()==C.addressof(slots)
        for index,count in ((13,13),(99,13),((1<<64)-1,13),(0,0)):
            assert request(index,count=count)==('error',b'that map slot is empty')
            assert bridge.query_count()==bridge.prepare_count()==0
        assert request(0,data=0)==('error',b'that map slot is empty')
        C.c_uint64.from_buffer(slots,0x58).value=0
        assert request(0)==('error',b'Checking saved games\xe2\x80\xa6 Please try again in a moment.')
        C.c_uint64.from_buffer(slots,0x58).value=NONE
        set_index(1);C.c_uint64.from_buffer(state).value=0
        assert request(1,reset=False)==('error',b'choose a map first')
        assert request(7,occupied=1)==('pending',None)
        assert state[0x7c]==b'\x01' and state[0x7d]==b'\x03'
        assert bridge.query_count()==1 and bridge.prepare_count()==0
        assert request(7,reset=False,occupied=1)==('path',paths[7],1)
        assert state[0x7c]==b'\x00'
        assert request(7,prepare_ok=0)==('error',b'slot preparation failed')
        # Execute the entire original Rust action dispatcher and epilogue.
        # This checks the actual state transitions surrounding the patched arm.
        tick=C.c_uint32(0)
        state_res=t.Res(C.addressof(state),0,C.addressof(tick),23,31)
        catalog_res=t.Res(C.addressof(catalog),0,None,0,0)
        settings=C.create_string_buffer(0x2200)
        settings_res=t.Res(C.addressof(settings),0,None,0,0)
        context=C.create_string_buffer(0x98)
        for offset,ptr in ((8,state_res),(0x10,settings_res),(0x88,catalog_res)):
            C.c_uint64.from_buffer(context,offset).value=C.addressof(ptr)
        def action(tag,index=0,byte1=None):
            value=t.Action(tag,index,0)
            if byte1 is not None:C.c_uint8.from_address(C.addressof(value)+1).value=byte1
            C.c_uint64.from_buffer(context).value=C.addressof(value)
            out=t.Str()
            bridge.drive_action(0x1447084b0+bias,C.byref(out),C.addressof(context))
            assert out.capacity==NONE
            assert bridge.allocations_live()==0
        for i in range(len(NAMES)):
            C.memset(C.addressof(state),0,C.sizeof(state));tick.value=0
            action(0)
            assert state[0x8b]==b'\x01' and state[0x8d]==b'\x01'
            action(20,i)
            assert C.c_uint64.from_buffer(state).value==1
            assert C.c_uint64.from_buffer(state,8).value==i
            assert state[0x8d]==b'\x02' and state[0x82]==b'\x01' and tick.value==31
            action(25)
            assert state[0x8d]==b'\x01'
            action(20,i)
            action(22,byte1=2)
            assert state[0x8c]==b'\x02' and state[0x8d]==b'\x04'
            action(13,byte1=1)
            assert state[0x84]==b'\x01' and state[0x8d]==b'\x0b'
            assert request(i,reset=False)==('path',paths[i],i%2)
            assert C.c_uint64.from_buffer(state,8).value==i
        print(f'PASS bias={bias:#x}: actual Text component writes/equality/UTF-8/cleanup; complete New Game/map/Back/settings dispatch and request functions preserve all 13 package paths/sources; readiness, bounds, save confirmation/retry and preparation errors; actual game allocator shim and CLI fallback flags; no heap leaks')
    finally:
        for page in reversed(mapped):assert t.libc.munmap(page,4096)==0

if __name__=='__main__':
    for bias in (0,0x20000000):test_audit(bias)

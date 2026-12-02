from pathlib import Path
import ctypes as C
import hashlib,json,struct,sys

ROOT=Path(__file__).resolve().parent
legacy='--legacy-startup' in sys.argv
legacy_label='--legacy-label' in sys.argv
legacy_launch='--legacy-launch' in sys.argv
legacy_world='--legacy-world' in sys.argv
legacy_version='v022' if legacy else 'v023' if legacy_label else 'v024' if legacy_launch else 'v025' if legacy_world else None
spec=json.loads((ROOT/(f'previous-menu-{legacy_version}.json' if legacy_version else 'menu-patch-data.json')).read_text())
addresses=spec['test_addresses']
if legacy_version:
    original_path=ROOT/'game.exe'
    if not original_path.exists():original_path=ROOT.parent/'game.exe'
    original=original_path.read_bytes()
    old=bytearray(original)
    for item in spec['patches']:
        start=item['offset'];data=bytes.fromhex(item['patched'])
        old[start:start+len(data)]=data
    old.extend((ROOT/f'previous-menu-{legacy_version}-payload.bin').read_bytes())
    image=bytes(old)
    addresses.update({'loader_entry':0x1445f284e,'loader_continuation':0x1445f285c,'menu_jump_table':0x1494d80e0})
else:
    image=(ROOT/'game-menu-test.exe').read_bytes()
addresses.update({
    'map_label':0x143a9a5f2,'map_label_continuation':0x143a9bd80,
    'map_label_panic':0x143a9c86a,'map_label_location':0x1493e6498,
    'map_label_fallback_text':0x1493e4ced
})
assert hashlib.sha256(image).hexdigest()==spec['patched_sha256']
pe=struct.unpack_from('<I',image,0x3c)[0];opt=pe+24
base=struct.unpack_from('<Q',image,opt+24)[0]
section_table=opt+struct.unpack_from('<H',image,pe+20)[0]
sections=[]
for i in range(struct.unpack_from('<H',image,pe+6)[0]):
    p=section_table+40*i
    vs,rva,rawsize,raw=struct.unpack_from('<IIII',image,p+8)
    sections.append((image[p:p+8].rstrip(b'\0').decode(),rva,vs,raw,rawsize))
def file_offset(address):
    for _,rva,vs,raw,rawsize in sections:
        if base+rva<=address<base+rva+rawsize:return raw+address-base-rva
    raise ValueError(hex(address))

libc=C.CDLL(None,use_errno=True)
libc.mmap.argtypes=[C.c_void_p,C.c_size_t,C.c_int,C.c_int,C.c_int,C.c_long]
libc.mmap.restype=C.c_void_p
libc.munmap.argtypes=[C.c_void_p,C.c_size_t]
bridge=C.CDLL(str(ROOT/'test_bridge.so'))
bridge.allocation_address.restype=C.c_void_p
bridge.copy_address.restype=C.c_void_p
bridge.allocations_live.restype=C.c_uint64

class Str(C.Structure): _fields_=[('capacity',C.c_uint64),('data',C.c_void_p),('length',C.c_uint64)]
class Action(C.Structure): _fields_=[('tag',C.c_uint64),('index',C.c_uint64),('reserved',C.c_uint64)]
class Row(C.Structure): _fields_=[('title',Str),('action',Action),('description',Str)]
class Vec(C.Structure): _fields_=[('capacity',C.c_uint64),('data',C.POINTER(Row)),('length',C.c_uint64)]
class Map(C.Structure): _fields_=[('path',Str),('source',C.c_uint64),('title',Str),('slug',Str)]
class Catalog(C.Structure): _fields_=[('capacity',C.c_uint64),('data',C.POINTER(Map)),('length',C.c_uint64)]
class Res(C.Structure): _fields_=[('data',C.c_void_p),('pad',C.c_uint64),('tick',C.c_void_p),('tick_value',C.c_uint32),('current_tick',C.c_uint32)]
assert C.sizeof(Map)==80 and C.sizeof(Row)==72 and Row.action.offset==24
bridge.drive_builder.argtypes=[C.c_void_p,C.POINTER(Vec),C.POINTER(Catalog)]
bridge.drive_adapter.argtypes=[C.c_void_p,C.POINTER(Vec)]
bridge.drive_menu_page.argtypes=[C.c_void_p,C.POINTER(Vec),C.c_uint64]
bridge.drive_selection.argtypes=[C.c_void_p,C.POINTER(Action),C.c_void_p]
bridge.drive_selection.restype=C.c_uint64
bridge.drive_capture.argtypes=[C.c_void_p,C.c_void_p]
bridge.drive_capture_abi.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p]
bridge.release_rows.argtypes=[C.POINTER(Vec)]
bridge.release_string.argtypes=[C.POINTER(Str)]
bridge.drive_map_label.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p]
bridge.drive_map_label.restype=C.c_uint64

def make_catalog(names):
    maps=(Map*len(names))();buffers=[]
    for i,name in enumerate(names):
        b=C.create_string_buffer(name);buffers.append(b)
        maps[i].title=Str(len(name),C.addressof(b),len(name))
        slug=b'main-map-v2' if name==b'Spruce Valley' else f'map-{i}'.encode()
        s=C.create_string_buffer(slug);buffers.append(s)
        maps[i].slug=Str(len(slug),C.addressof(s),len(slug))
    return Catalog(len(names),maps,len(names)),(maps,buffers)
def row_text(value):return C.string_at(value.data,value.length)
def check_rows(out,names):
    assert out.length==out.capacity==len(names)+1
    for i,name in enumerate(names):
        row=out.data[i]
        assert row_text(row.title)==(name or b'Unnamed map')
        assert row.action.tag==20 and row.action.index==i and row.action.reserved==0
        assert row_text(row.description)==b'Choose difficulty next'
    assert row_text(out.data[len(names)].title)==b'BACK'
    assert out.data[len(names)].action.tag==25
    assert row_text(out.data[len(names)].description)==b'Return to the main menu'

def test_bias(bias):
    mapped=[]
    def map_page(address,content=None):
        page=address&-4096
        if page in mapped:return
        result=libc.mmap(page,4096,7,0x100022,-1,0)
        if result!=page:raise OSError(C.get_errno(),f'Cannot map test address {page:#x}: {result}')
        mapped.append(page)
        if content is not None:C.memmove(page,content,len(content))
    def install(address,data):
        map_page(address)
        if ((address+len(data)-1)&-4096)!=(address&-4096):map_page(address+len(data)-1)
        C.memmove(address,data,len(data))
    try:
        for name,rva,vs,raw,rawsize in sections:
            if name in ('.gwmap','.gwstate'):
                install(base+rva+bias,image[raw:raw+rawsize])
        for key in ('adapter','old_epilogue','selection','capture_entry','loader_entry','old_entry','menu_jump_table',
                    'map_label','map_label_continuation','map_label_panic','map_label_fallback_text'):
            start=addresses[key];page=start&-4096
            off=file_offset(page)
            map_page(page+bias,image[off:off+4096])
        install(addresses['capture_continuation']+bias,b'\xc3')
        install(addresses['loader_continuation']+bias,b'\xc3')
        install(addresses['selection_success']+bias,bytes.fromhex('31c0c3'))
        install(addresses['selection_failure']+bias,bytes.fromhex('b801000000c3'))
        install(addresses['map_label_continuation']+bias,bytes.fromhex('31c0c3'))
        # Observe a bounds panic without invoking Rust's process-ending panic.
        install(addresses['map_label_panic']+bias,bytes.fromhex('b801000000c3'))
        for key,target in [('allocator',bridge.allocation_address()),('copy',bridge.copy_address())]:
            install(addresses[key]+bias,b'\x48\xb8'+struct.pack('<Q',target)+b'\xff\xe0')
        # Reproduce the real order: discovery completes, startup creates all
        # menu pages, and the update system has not run. Use the actual patched
        # scanner instructions AND the original Rust menu entry/prologue/table.
        names=[b'Alpine Valley 4K',b'DIGGING PHYSICS HILL',b'DOZER TEST BENCH',b'Spruce Valley',
               b'MUD+ TEST RANGE',b'SHAKER YARD',b'Texture Blend Test',b'Titan Canyon v0.06',
               b'Tree Test',b'TROMMEL TEST BENCH',b'VEHICLE LIGHTING YARD',b'vehicle test',b'X75F TEST YARD']
        catalog,keep=make_catalog(names)
        loader_frame=C.create_string_buffer(0x32000)
        C.memmove(C.addressof(loader_frame)+0x1af60,C.byref(catalog),24)
        startup_abi=(C.c_uint64*6)()
        bridge.drive_capture_abi(addresses['loader_entry']+bias,C.addressof(loader_frame),startup_abi)
        assert startup_abi[0]==len(names)
        assert C.c_uint64.from_buffer(loader_frame,0x30580).value==len(names)
        assert list(startup_abi)[2:]==[0x1111222233334444,0x2222333344445555,0x3333444455556666,0x4444555566667777]
        # The loader's stack header can be reused after it transfers ownership.
        # Startup must read the independent borrowed snapshot, never that frame.
        C.memset(C.addressof(loader_frame)+0x1af60,0xA5,24)
        startup_out=Vec()
        bridge.drive_menu_page(addresses['old_entry']+bias,C.byref(startup_out),1)
        if legacy:
            assert startup_out.length==1 and row_text(startup_out.data[0].title)==b'BACK'
            bridge.release_rows(C.byref(startup_out));assert bridge.allocations_live()==0
            print(f'REPRODUCED bias={bias:#x}: old v0.2.2 creates no map choices before the update system runs, despite 13 discovered maps')
            return
        check_rows(startup_out,names)
        seeded=C.c_uint64.from_address(addresses['state']+bias).value
        assert seeded==addresses['state']+bias+8
        assert C.string_at(seeded,24)==C.string_at(C.byref(catalog),24)
        assert C.c_uint64.from_address(addresses['state']+bias+32).value==1
        assert C.c_uint64.from_address(addresses['state']+bias+40).value==1
        assert C.c_uint64.from_address(addresses['state']+bias+48).value==seeded
        assert C.c_uint64.from_address(addresses['state']+bias+56).value==seeded
        bridge.release_rows(C.byref(startup_out));assert bridge.allocations_live()==0
        print(f'PASS bias={bias:#x}: 13 discovered maps build 13 map rows plus BACK through the real menu entry before any update capture')
        # Match the exact crash-site fingerprint before exercising the old
        # offending branch and the new catalog-based label clone/write path.
        loc_offset=file_offset(addresses['map_label_location'])
        file_ptr,file_len,line,column=struct.unpack_from('<QQII',image,loc_offset)
        source=image[file_offset(file_ptr):file_offset(file_ptr)+file_len].decode().replace('\\','/')
        site='S-'+hashlib.sha256(f'{source}:{line}'.encode()).hexdigest()[:24]
        assert source=='crates/groundwork_simulator_app/src/overlays/start_menu/update_start_menu.rs'
        assert line==1648 and column==20 and site=='S-91a5d74813d8a19f73314d90'
        label_frame=C.create_string_buffer(0x300)
        C.c_uint64.from_buffer(label_frame,0x10).value=C.addressof(catalog)
        restored_r12=0x5555666677778888
        C.c_uint64.from_buffer(label_frame,0x1c0).value=restored_r12
        label_abi=(C.c_uint64*2)()
        def update_label(index):
            C.memset(C.addressof(label_frame)+0x180,0,24)
            index_value=C.c_uint64(index)
            status=bridge.drive_map_label(addresses['map_label']+bias,C.addressof(label_frame),
                                          C.byref(index_value),label_abi)
            value=Str.from_buffer(label_frame,0x180)
            result=row_text(value) if status==0 else None
            bridge.release_string(C.byref(value))
            assert bridge.allocations_live()==0
            return status,result
        if legacy_label:
            assert update_label(0)==(0,b'Spruce Valley')
            assert update_label(1)==(1,None)
            print(f'REPRODUCED bias={bias:#x}: v0.2.3 map row 1 reaches the exact bounds-panic site {site}; row 0 incorrectly displays Spruce Valley')
            return
        for index,name in enumerate(names):
            assert update_label(index)==(0,name)
            assert list(label_abi)==[restored_r12,23]
        for index in (len(names),99,(1<<64)-1):
            assert update_label(index)==(0,b'The campaign worksite')
            assert list(label_abi)==[restored_r12,23]
        C.c_uint64.from_buffer(label_frame,0x10).value=0
        assert update_label(0)==(0,b'The campaign worksite')
        empty_catalog=Catalog(0,C.POINTER(Map)(),0)
        C.c_uint64.from_buffer(label_frame,0x10).value=C.addressof(empty_catalog)
        assert update_label(0)==(0,b'The campaign worksite')
        C.c_uint64.from_buffer(label_frame,0x10).value=C.addressof(catalog)
        saved_title=catalog.data[0].title
        title_copy=Str(saved_title.capacity,saved_title.data,saved_title.length)
        catalog.data[0].title=Str(0,1,0)
        assert update_label(0)==(0,b'')
        assert list(label_abi)==[restored_r12,23]
        catalog.data[0].title=title_copy
        saved_data=catalog.data
        data_copy=C.cast(C.cast(saved_data,C.c_void_p).value,C.POINTER(Map))
        catalog.data=C.POINTER(Map)()
        assert update_label(0)==(0,b'The campaign worksite')
        catalog.data=data_copy
        print(f'PASS bias={bias:#x}: all 13 map labels refresh from the correct index, bounds/null/empty cases remain safe, R12/R11 survive, no string allocation leaks; matches reported crash site {site}')
        sets=[[],[b'Spruce Valley'],[b'Spruce Valley',b'Titan Canyon',b'DOZER TEST BENCH'],[b'',b'Canyon & creek',b'\xe5\xb1\xb1\xe8\xb0\xb7']]
        sets += [[('Map '+str(i)).encode() for i in range(n)] for n in (20,256,4096)]
        for names in sets:
            catalog,keep=make_catalog(names)
            before=C.string_at(catalog.data,C.sizeof(Map)*len(names))
            out=Vec()
            bridge.drive_builder(addresses['menu_build']+bias,C.byref(out),C.byref(catalog))
            check_rows(out,names)
            assert C.string_at(catalog.data,len(before))==before
            bridge.release_rows(C.byref(out));assert bridge.allocations_live()==0
        names=[b'Spruce Valley',b'Titan Canyon',b'DOZER TEST BENCH']
        catalog,keep=make_catalog(names)
        catalog_res=Res(C.addressof(catalog),0,None,0,0)
        frame=C.create_string_buffer(0x700)
        C.c_uint64.from_buffer(frame,0x630).value=C.addressof(catalog_res)
        C.c_uint64.from_buffer(frame,0x660).value=0x5555666677778888
        # Enter through the actual patched update-menu instruction, before
        # the existing page-0/page-1 branch can bypass the generic row builder.
        abi_result=(C.c_uint64*6)()
        bridge.drive_capture_abi(addresses['capture_entry']+bias,C.addressof(frame),abi_result)
        assert list(abi_result)==[
            0x5555666677778888,0x1111222233334444,0x1111222233334444,
            0x2222333344445555,0x3333444455556666,0x4444555566667777
        ]
        assert C.c_uint64.from_address(addresses['state']+bias).value==C.addressof(catalog)
        out=Vec()
        bridge.drive_adapter(addresses['adapter']+bias,C.byref(out))
        check_rows(out,names)
        bridge.release_rows(C.byref(out));assert bridge.allocations_live()==0
        context=C.create_string_buffer(0x98)
        state=C.create_string_buffer(0xa0)
        tick=C.c_uint32(0)
        state_res=Res(C.addressof(state),0,C.addressof(tick),23,31)
        C.c_uint64.from_buffer(context,8).value=C.addressof(state_res)
        C.c_uint64.from_buffer(context,0x88).value=C.addressof(catalog_res)
        for index in (0,1,2,3,99,(1<<64)-1):
            C.memset(C.addressof(state),0,C.sizeof(state));tick.value=0
            action=Action(20,index,0)
            status=bridge.drive_selection(addresses['selection']+bias,C.byref(action),C.addressof(context))
            if index<3:
                assert status==0
                assert C.c_uint64.from_buffer(state).value==1
                assert C.c_uint64.from_buffer(state,8).value==index
                assert state.raw[0x8d]==2 and tick.value==31
            else:
                assert status==1 and state.raw==b'\0'*C.sizeof(state) and tick.value==0
        C.c_uint64.from_address(addresses['state']+bias).value=0
        out=Vec();bridge.drive_adapter(addresses['adapter']+bias,C.byref(out))
        check_rows(out,[]);bridge.release_rows(C.byref(out));assert bridge.allocations_live()==0
        C.c_uint64.from_buffer(frame,0x630).value=0
        bridge.drive_capture_abi(addresses['capture_entry']+bias,C.addressof(frame),abi_result)
        assert C.c_uint64.from_address(addresses['state']+bias).value==0
        assert abi_result[0]==0x5555666677778888 and abi_result[2]==0x1111222233334444
        print(f'PASS bias={bias:#x}: native builder, 0..4096 maps, UTF-8/empty names, early catalog capture and argument preservation, real menu adapter, selection bounds and no allocation leaks')
    finally:
        for page in reversed(mapped):assert libc.munmap(page,4096)==0

if __name__=='__main__':
    for bias in (0,0x20000000):test_bias(bias)
    if not legacy_version:
        print('PASS: actual emitted startup scanner hook, real Rust menu entry/prologue/dispatch, payload, map-label clone/write path, update capture and selection handler executed under the native harness.')

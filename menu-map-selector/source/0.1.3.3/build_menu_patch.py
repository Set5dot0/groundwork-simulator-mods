from pathlib import Path
import hashlib, json, struct, subprocess, sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
import inspect_game as g

def align(n, step): return (n + step - 1) & -step

class Code:
    def __init__(self, address): self.address, self.data = address, bytearray()
    def emit(self, value): self.data.extend(bytes.fromhex(value)); return self
    def rel(self, opcode, target, tail=b''):
        op = bytes.fromhex(opcode)
        self.data.extend(op + struct.pack('<i', target - (self.address + len(self.data) + len(op) + 4 + len(tail))) + tail)
        return self

original = g.DATA
original_sha256 = '5683fbbba0d3ac74033b01a461245a4030afcc89046c674ef8817f2a9c2dd947'
if hashlib.sha256(original).hexdigest() != original_sha256:
    raise SystemExit('This builder requires the supported, unmodified Groundwork Simulator 0.1.3.3 game.exe.')
optional = g.OPT
section_table = optional + struct.unpack_from('<H', original, g.PE + 20)[0]
section_count = struct.unpack_from('<H', original, g.PE + 6)[0]
assert section_count == 6
code_rva = align(struct.unpack_from('<I', original, optional + 56)[0], 4096)
state_rva = code_rva + 4096
code_va, state_va = g.BASE + code_rva, g.BASE + state_rva
function_va = code_va + 64

link_script = ROOT / 'payload.ld'
link_script.write_text('SECTIONS { . = '+hex(function_va)+'; .payload : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
subprocess.run(['ld', '-T', str(link_script), '--entry=menu_build', '--no-undefined', '-o', str(ROOT/'menu_payload.elf'), str(ROOT/'menu_build.o')], check=True)
subprocess.run(['objcopy', '-O', 'binary', '--only-section=.payload', str(ROOT/'menu_payload.elf'), str(ROOT/'menu_code.bin')], check=True)
symbol_output = subprocess.check_output(['nm', '-S', str(ROOT/'menu_payload.elf')], text=True)
symbol = next(line.split() for line in symbol_output.splitlines() if line.endswith(' menu_build'))
assert int(symbol[0], 16) == function_va
function_size = int(symbol[1], 16)
c_code = (ROOT/'menu_code.bin').read_bytes()
assert c_code.startswith(bytes.fromhex('f30f1efa415741564989ce4155415455574c89cf564c89c6534883ec48'))
assert function_size <= len(c_code)

capture = Code(code_va)
# Capture before any page-specific branch, using only RAX. Replay the two
# overwritten instructions and preserve the other incoming argument registers.
capture.emit('488b8530060000').emit('4885c0')
capture.rel('0f84',code_va+19).emit('488b00')
capture.rel('488905', state_va)
capture.emit('48898db8040000').emit('488b8560060000').rel('e9', 0x144888bea)
assert len(capture.data) < 64
body = bytearray(capture.data)
body.extend(b'\x90'*(64-len(body)))
body.extend(c_code)
body.extend(b'\x90'*(align(len(body),16)-len(body)))
loader_capture = Code(code_va+len(body))
# The UI setup system creates every page before the update system runs. Keep
# a borrowed copy of the completed catalog header when map discovery finishes.
# Only RAX is scratch; both overwritten MOVs and its final value are replayed.
for frame_offset,state_offset in [(0x1c090,8),(0x1c098,16),(0x1c0a0,24)]:
    loader_capture.emit('488b85'+struct.pack('<I',frame_offset).hex())
    loader_capture.rel('488905',state_va+state_offset)
loader_capture.emit('48898500280300')
loader_capture.rel('488d05',state_va+8).rel('488905',state_va)
loader_capture.rel('48ff05',state_va+32)
loader_capture.emit('488b85a0c00100').rel('e9',0x144777520)
body.extend(loader_capture.data)
# The world-load consumer clones the queued request, then unconditionally
# replaces its first MapPath with the canonical campaign package. Preserve a
# nonempty requested path/source; retain the original fallback for no path.
world_path_guard = Code(code_va+len(body))
world_path_guard.emit('48837d4000').rel('0f85',0x143a7a960)
world_path_guard.emit('4d85e4').rel('0f84',0x143a7a856)
world_path_guard.rel('e9',0x143a7a7e5)
body.extend(world_path_guard.data)
# Preserve TEST's zero flag on the original developer-argument fallback,
# and allow only the existing map argument to use the standard parser path.
cli_cave = Code(code_va+len(body))
cli_fallback = cli_cave.address+45
cli_cave.emit('4885db').rel('0f88',0x144b1c2ae)
cli_cave.emit('4883fb03').rel('0f85',cli_fallback)
cli_cave.emit('66813a6d61').rel('0f85',cli_fallback)
cli_cave.emit('807a0270').rel('0f85',cli_fallback)
cli_cave.rel('e9',0x144b1c220)
assert cli_cave.address+len(cli_cave.data)==cli_fallback
cli_cave.emit('4885db').rel('e9',0x144b1c401)
body.extend(cli_cave.data)

body.extend(b'\0'*(align(len(body),4)-len(body)))
unwind_offset = len(body)
# Win64 unwind metadata for this exact GCC-generated prologue: 8 saved
# nonvolatile registers and a 72-byte stack allocation, with no frame register.
unwind = bytes([1,29,9,0, 29,0x82,25,0x30,21,0x60,17,0x70,16,0x50,15,0xC0,13,0xD0,8,0xE0,6,0xF0,0,0])
body.extend(unwind)
assert len(body) < 4096
code_virtual_size = len(body)
code_raw_size = align(len(body),512)
code_raw = align(len(original),512)
state_raw = code_raw + code_raw_size
final_size = state_raw + 512
append = bytearray(b'\0'*(code_raw-len(original)))
append.extend(body)
append.extend(b'\0'*(code_raw_size-len(body)))
append.extend(b'\0'*512)

adapter = Code(0x144882c2f)
adapter.emit('4c89f1').rel('488b15',state_va)
adapter.rel('48ff05',state_va+40).rel('488915',state_va+48)
adapter.rel('48833d',state_va+40,b'\x01')
first_catalog_store_end = adapter.address+len(adapter.data)+2+7
adapter.emit('7507').rel('488915',state_va+56)
assert adapter.address+len(adapter.data)==first_catalog_store_end
adapter.rel('4c8d05',0x14872e5d0).rel('4c8d0d',0x148c46546)
adapter.rel('e8',function_va).rel('e9',0x144883740)
adapter_region_size=0x144882c71-adapter.address
assert len(adapter.data)<=adapter_region_size
adapter.data.extend(b'\x90'*(adapter_region_size-len(adapter.data)))

selection = Code(0x14488f3e2)
selection.emit('4c8b4008').emit('488b8288000000').emit('488b00')
selection.emit('4c3b4010').rel('0f83',0x14488fbef)
selection.emit('488b4208').emit('8b481c').emit('488b5010').emit('890a')
selection.emit('488b08').emit('48c70101000000').emit('4c894108')
selection.emit('4889c8').emit('c6818d00000002').rel('e9',0x14488ee3b)
selection_size = 0x14488f433-0x14488f3e2
assert len(selection.data) <= selection_size
selection.data.extend(b'\x90'*(selection_size-len(selection.data)))

# The label-refresh system separately indexes a one-element campaign array.
# Its bounds panic is the location from the user's failed v0.2.3 startup.
# Resolve this row's catalog index directly, then reuse the game's existing
# title clone/write path. Preserve R11 and restore R12 and R15 as the native path expects.
map_label = Code(0x143a40038)
map_label.emit('498b08').emit('488b4518').emit('4c8ba5d0010000').emit('4c8bbdb0010000')
map_label.emit('4885c0').rel('0f84',0x143a401e3)
map_label.emit('483b4810').rel('0f83',0x143a401e3)
map_label.emit('488b4008').emit('4885c0').rel('0f84',0x143a401e3)
map_label.emit('486bc950').rel('e9',0x143a400ac)
map_label_region_size = 0x143a400ac-map_label.address
assert len(map_label.data) <= map_label_region_size
map_label.data.extend(b'\x90'*(map_label_region_size-len(map_label.data)))

patches = []
def patch(off, value, purpose):
    before = original[off:off+len(value)]
    assert len(before) == len(value)
    patches.append({'offset':off,'original':before.hex().upper(),'patched':value.hex().upper(),'purpose':purpose})
def patch32(off,value,purpose): patch(off,struct.pack('<I',value),purpose)
def patch_code(address,value,purpose): patch(g.offset(address),bytes(value),purpose)

filter_code = Code(0x1447778fb).rel('e9',0x144777967).data
filter_code.extend(b'\x90'*(0x144777922-0x1447778fb-len(filter_code)))
patch_code(0x1447778fb,filter_code,'Keep extension/manifest validation and scan all map filenames')
patch_code(0x144882c2f,adapter.data,'Build the Choose a Map page from the loaded map catalog')
patch_code(0x14488f3e2,selection.data,'Select the clicked map index and continue to difficulty selection')
entry_capture = Code(0x144888bdc).rel('e9',code_va).data
entry_capture.extend(b'\x90'*(14-len(entry_capture)))
patch_code(0x144888bdc,entry_capture,'Capture the live map catalog before routing any menu page')
loader_hook=Code(0x144777512).rel('e9',loader_capture.address).data
loader_hook.extend(b'\x90'*(14-len(loader_hook)))
patch_code(0x144777512,loader_hook,'Seed map-catalog data when discovery finishes, before startup creates menu pages')
patch_code(map_label.address,map_label.data,'Refresh each map label by catalog index instead of the one-map campaign array')
# The fresh-game request builder had its own campaign slot check and slug
# search. Keep its error, save-slot and path-clone logic, but choose the actual
# catalog entry. The separate saved-game path resolver remains unchanged.
request_route=Code(0x144887c29).rel('e9',0x144887f07).data
request_route.extend(b'\x90'*(0x144887c34-0x144887c29-len(request_route)))
patch_code(0x144887c29,request_route,'Route fresh-game map selection through the catalog-index lookup')
request_lookup=Code(0x144887f07)
request_lookup.emit('488b4208').emit('4839f8').rel('0f83',0x144887c34)
request_lookup.emit('4d85e4').rel('0f84',0x144887c34)
request_lookup.emit('486bf850').rel('e9',0x144887f5c)
request_lookup.data.extend(b'\x90'*(0x144887f5c-request_lookup.address-len(request_lookup.data)))
patch_code(request_lookup.address,request_lookup.data,'Launch the selected catalog map, preserving its package path and source')
world_path_hook=Code(0x143a7a7e0).rel('e9',world_path_guard.address).data
assert len(world_path_hook)==5
patch_code(0x143a7a7e0,world_path_hook,'Keep the queued map path/source in the world loader instead of replacing it with main-map')

cli_hook = Code(0x144b1c2a8).rel('e9',cli_cave.address).emit('90')
patch_code(cli_hook.address,cli_hook.data,'Accept only the map argument at the developer-argument check')

patch(g.PE+6,struct.pack('<H',8),'Add code and writable state sections')
patch32(optional+4,struct.unpack_from('<I',original,optional+4)[0]+code_raw_size,'Update executable code size')
patch32(optional+8,struct.unpack_from('<I',original,optional+8)[0]+512,'Update initialized data size')
patch32(optional+56,state_rva+4096,'Update mapped image size')

def header(name, virtual_size, rva, raw_size, raw, flags):
    return struct.pack('<8sIIIIIIHHI',name.encode().ljust(8,b'\0'),virtual_size,rva,raw_size,raw,0,0,0,0,flags)
headers = header('.gwmap',code_virtual_size,code_rva,code_raw_size,code_raw,0x60000020)
headers += header('.gwstate',64,state_rva,512,state_raw,0xC0000040)
header_offset = section_table+section_count*40
assert header_offset+len(headers) <= struct.unpack_from('<I',original,optional+60)[0]
assert set(original[header_offset:header_offset+len(headers)]) <= {0}
patch(header_offset,headers,'Describe the added executable code and map-catalog pointer sections')

pdata_index = next(i for i,s in enumerate(g.SECTIONS) if s[0]=='.pdata')
pdata = g.SECTIONS[pdata_index]
assert pdata[2]+12 <= pdata[4]
pdata_append = pdata[3]+pdata[2]
assert set(original[pdata_append:pdata_append+12]) <= {0}
new_function = struct.pack('<III',code_rva+64,code_rva+64+function_size,code_rva+unwind_offset)
patch(pdata_append,new_function,'Register Win64 unwind information for the new menu-building function')
patch32(section_table+pdata_index*40+8,pdata[2]+12,'Extend the exception table over unused padding')
exception_directory = optional+112+3*8
assert struct.unpack_from('<II',original,exception_directory)==(pdata[1],pdata[2])
patch32(exception_directory+4,pdata[2]+12,'Expose the added unwind table entry')

modified = bytearray(original)
ranges=[]
for item in patches:
    off=item['offset'];before=bytes.fromhex(item['original']);after=bytes.fromhex(item['patched'])
    assert len(before)==len(after)
    assert modified[off:off+len(before)]==before
    assert all(off+len(after)<=a or off>=z for a,z in ranges)
    ranges.append((off,off+len(after)))
    modified[off:off+len(after)]=after
modified.extend(append)
assert len(modified)==final_size
output = ROOT/'game-menu-test.exe'
output.write_bytes(modified)
(ROOT/'menu-payload.bin').write_bytes(append)
metadata = {
    'version':'0.3.0',
    'game_build':'0.1.3.3',
    'original_sha256':original_sha256,
    'patched_sha256':hashlib.sha256(modified).hexdigest(),
    'file_size':len(original),'patched_file_size':len(modified),
    'payload_file':'menu-payload.bin','payload_sha256':hashlib.sha256(append).hexdigest(),
    'patches':patches,
    'test_addresses':{
        'capture':code_va,'capture_entry':0x144888bdc,'capture_continuation':0x144888bea,
        'loader_capture':loader_capture.address,'loader_entry':0x144777512,'loader_continuation':0x144777520,
        'menu_jump_table':0x1499312cc,
        'menu_build':function_va,'menu_build_size':function_size,
        'adapter':adapter.address,'selection':selection.address,
        'state':state_va,'old_entry':0x144881890,'old_epilogue':0x144883740,
        'selection_success':0x14488ee3b,'selection_failure':0x14488fbef,
        'allocator':0x14872e5d0,'copy':0x148c46546,
        'map_label':map_label.address,'map_label_continuation':0x143a41867,
        'map_label_panic':0x143a422ea,'map_label_location':0x149832980,
        'map_label_fallback_text':0x14983109d,
        'request_entry':0x144887bd0,'action_entry':0x14488ed10,
        'action_jump_table':0x14993157c,'stack_probe':0x148c457e0,
        'slot_query':0x144ad70f0,'slot_prepare':0x144adb6a0,
        'heap_get_iat':0x149014bc8,'heap_allocate_iat':0x149014bb0,'heap_free_iat':0x149014bc0,
        'cli_entry':0x144b1c2a8,'cli_cave':cli_cave.address,
        'world_path_entry':0x143a7a7e0,'world_path_continue':0x143a7a960,
        'world_path_guard':world_path_guard.address,
        'request_handoff':0x144891250,'queue_request':0x145c50970,'clone_request':0x1430d1040,
        'unwind_rva':code_rva+unwind_offset
    }
}
(ROOT/'menu-patch-data.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps({'file':str(output),'original_bytes':len(original),'patched_bytes':len(modified),'payload_bytes':len(append),'patch_regions':len(patches),'code_bytes':function_size,'sha256':metadata['patched_sha256']},indent=2))

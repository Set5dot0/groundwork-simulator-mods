from pathlib import Path
import hashlib, json, struct, subprocess, sys, re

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
prior_path = ROOT / 'previous-cli-patch-data.json'
if not prior_path.exists():
    prior_path = ROOT.parent / 'map_cli_patch_metadata.json'
prior = json.loads(prior_path.read_text())
previous_menu_path = ROOT / 'previous-menu-v02.json'
previous_menu = json.loads(previous_menu_path.read_text()) if previous_menu_path.exists() else None
previous_menu_022_path = ROOT / 'previous-menu-v022.json'
previous_menu_022 = json.loads(previous_menu_022_path.read_text()) if previous_menu_022_path.exists() else None
previous_menu_023_path = ROOT / 'previous-menu-v023.json'
previous_menu_023 = json.loads(previous_menu_023_path.read_text()) if previous_menu_023_path.exists() else None
previous_menu_024_path = ROOT / 'previous-menu-v024.json'
previous_menu_024 = json.loads(previous_menu_024_path.read_text()) if previous_menu_024_path.exists() else None
previous_menu_025_path = ROOT / 'previous-menu-v025.json'
previous_menu_025 = json.loads(previous_menu_025_path.read_text()) if previous_menu_025_path.exists() else None
assert hashlib.sha256(original).hexdigest() == prior['original_sha256']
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
capture.emit('4889cf').emit('488b8560060000').rel('e9', 0x144701e46)
assert len(capture.data) < 64
body = bytearray(capture.data)
body.extend(b'\x90'*(64-len(body)))
body.extend(c_code)
body.extend(b'\x90'*(align(len(body),16)-len(body)))
loader_capture = Code(code_va+len(body))
# The UI setup system creates every page before the update system runs. Keep
# a borrowed copy of the completed catalog header when map discovery finishes.
# Only RAX is scratch; both overwritten MOVs and its final value are replayed.
for frame_offset,state_offset in [(0x1af60,8),(0x1af68,16),(0x1af70,24)]:
    loader_capture.emit('488b85'+struct.pack('<I',frame_offset).hex())
    loader_capture.rel('488905',state_va+state_offset)
loader_capture.emit('48898580050300')
loader_capture.rel('488d05',state_va+8).rel('488905',state_va)
loader_capture.rel('48ff05',state_va+32)
loader_capture.emit('488b8570af0100').rel('e9',0x1445f285c)
body.extend(loader_capture.data)
# The world-load consumer clones the queued request, then unconditionally
# replaces its first MapPath with the canonical campaign package. Preserve a
# nonempty requested path/source; retain the original fallback for no path.
world_path_guard = Code(code_va+len(body))
world_path_guard.emit('48837d4000').rel('0f85',0x143bda160)
world_path_guard.emit('4d85e4').rel('0f84',0x143bda056)
world_path_guard.rel('e9',0x143bd9fe5)
body.extend(world_path_guard.data)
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

adapter = Code(0x1446fbbaf)
adapter.emit('4c89f1').rel('488b15',state_va)
adapter.rel('48ff05',state_va+40).rel('488915',state_va+48)
adapter.rel('48833d',state_va+40,b'\x01')
first_catalog_store_end = adapter.address+len(adapter.data)+2+7
adapter.emit('7507').rel('488915',state_va+56)
assert adapter.address+len(adapter.data)==first_catalog_store_end
adapter.rel('4c8d05',0x148392770).rel('4c8d0d',0x1488a87e0)
adapter.rel('e8',function_va).rel('e9',0x1446fc6c0)
adapter_region_size=0x1446fbbf1-adapter.address
assert len(adapter.data)<=adapter_region_size
adapter.data.extend(b'\x90'*(adapter_region_size-len(adapter.data)))

selection = Code(0x144708b82)
selection.emit('4c8b4008').emit('488b8288000000').emit('488b00')
selection.emit('4c3b4010').rel('0f83',0x14470938f)
selection.emit('488b4208').emit('8b481c').emit('488b5010').emit('890a')
selection.emit('488b08').emit('48c70101000000').emit('4c894108')
selection.emit('4889c8').emit('c6818d00000002').rel('e9',0x1447085db)
selection_size = 0x144708bd3-0x144708b82
assert len(selection.data) <= selection_size
selection.data.extend(b'\x90'*(selection_size-len(selection.data)))

# The label-refresh system separately indexes a one-element campaign array.
# Its bounds panic is the location from the user's failed v0.2.3 startup.
# Resolve this row's catalog index directly, then reuse the game's existing
# title clone/write path. Preserve R11 and restore R12 just as that path expects.
map_label = Code(0x143a9a5f2)
map_label.emit('498b08').emit('488b4510').emit('4c8ba5c0010000')
map_label.emit('4885c0').rel('0f84',0x143a9a7a3)
map_label.emit('483b4810').rel('0f83',0x143a9a7a3)
map_label.emit('488b4008').emit('4885c0').rel('0f84',0x143a9a7a3)
map_label.emit('486bc950').rel('e9',0x143a9a66c)
map_label_region_size = 0x143a9a66c-map_label.address
assert len(map_label.data) <= map_label_region_size
map_label.data.extend(b'\x90'*(map_label_region_size-len(map_label.data)))

patches = [dict(item) for item in prior['patches']]
# Preserve TEST's zero flag when a non-map argument falls back to the original
# parser. The old CLI exception used CMP flags, changing the empty-string case.
cli_cave = Code(0x148c5ae80)
cli_fallback = cli_cave.address+45
cli_cave.emit('4885db').rel('0f88',0x14497ac5e)
cli_cave.emit('4883fb03').rel('0f85',cli_fallback)
cli_cave.emit('66813a6d61').rel('0f85',cli_fallback)
cli_cave.emit('807a0270').rel('0f85',cli_fallback)
cli_cave.rel('e9',0x14497abd0)
assert cli_cave.address+len(cli_cave.data)==cli_fallback
cli_cave.emit('4885db').rel('e9',0x14497adb1)
text_section = next(s for s in g.SECTIONS if s[0]=='.text')
for item in patches:
    if item['offset']==g.offset(cli_cave.address):
        item['original']=original[item['offset']:item['offset']+len(cli_cave.data)].hex().upper()
        assert set(bytes.fromhex(item['original']))=={0}
        item['patched']=cli_cave.data.hex().upper()
        item['purpose']='Accept the exact map argument and preserve original fallback TEST flags'
    elif item['purpose']=='Extend executable section over previously unused padding':
        size=cli_cave.address+len(cli_cave.data)-(g.BASE+text_section[1])
        assert size<=text_section[4]
        item['patched']=struct.pack('<I',size).hex().upper()
def patch(off, value, purpose):
    before = original[off:off+len(value)]
    assert len(before) == len(value)
    patches.append({'offset':off,'original':before.hex().upper(),'patched':value.hex().upper(),'purpose':purpose})
def patch32(off,value,purpose): patch(off,struct.pack('<I',value),purpose)
def patch_code(address,value,purpose): patch(g.offset(address),bytes(value),purpose)

filter_code = Code(0x1445f2c37).rel('e9',0x1445f2ca3).data
filter_code.extend(b'\x90'*(0x1445f2c5e-0x1445f2c37-len(filter_code)))
patch_code(0x1445f2c37,filter_code,'Keep extension/manifest validation and scan all map filenames')
patch_code(0x1446fbbaf,adapter.data,'Build the Choose a Map page from the loaded map catalog')
patch_code(0x144708b82,selection.data,'Select the clicked map index and continue to difficulty selection')
entry_capture = Code(0x144701e3c).rel('e9',code_va).data
entry_capture.extend(b'\x90'*(10-len(entry_capture)))
patch_code(0x144701e3c,entry_capture,'Capture the live map catalog before routing any menu page')
loader_hook=Code(0x1445f284e).rel('e9',loader_capture.address).data
loader_hook.extend(b'\x90'*(14-len(loader_hook)))
patch_code(0x1445f284e,loader_hook,'Seed map-catalog data when discovery finishes, before startup creates menu pages')
patch_code(map_label.address,map_label.data,'Refresh each map label by catalog index instead of the one-map campaign array')
# The fresh-game request builder had its own campaign slot check and slug
# search. Keep its error, save-slot and path-clone logic, but choose the actual
# catalog entry. The separate saved-game path resolver remains unchanged.
request_route=Code(0x144700e89).rel('e9',0x144701167).data
request_route.extend(b'\x90'*(0x144700e94-0x144700e89-len(request_route)))
patch_code(0x144700e89,request_route,'Route fresh-game map selection through the catalog-index lookup')
request_lookup=Code(0x144701167)
request_lookup.emit('488b4208').emit('4839f8').rel('0f83',0x144700e94)
request_lookup.emit('4d85e4').rel('0f84',0x144700e94)
request_lookup.emit('486bf850').rel('e9',0x1447011bc)
request_lookup.data.extend(b'\x90'*(0x1447011bc-request_lookup.address-len(request_lookup.data)))
patch_code(request_lookup.address,request_lookup.data,'Launch the selected catalog map, preserving its package path and source')
world_path_hook=Code(0x143bd9fe0).rel('e9',world_path_guard.address).data
assert len(world_path_hook)==5
patch_code(0x143bd9fe0,world_path_hook,'Keep the queued map path/source in the world loader instead of replacing it with main-map')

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
    'version':'0.2.6-world-loader-selection',
    'original_sha256':prior['original_sha256'],
    'prior_patch_sha256':prior['patched_sha256'],
    'patched_sha256':hashlib.sha256(modified).hexdigest(),
    'file_size':len(original),'patched_file_size':len(modified),
    'payload_file':'menu-payload.bin','payload_sha256':hashlib.sha256(append).hexdigest(),
    'patches':patches,'prior_patches':prior['patches'],
    'test_addresses':{
        'capture':code_va,'capture_entry':0x144701e3c,'capture_continuation':0x144701e46,
        'loader_capture':loader_capture.address,'loader_entry':0x1445f284e,'loader_continuation':0x1445f285c,
        'menu_jump_table':0x1494d80e0,
        'menu_build':function_va,'menu_build_size':function_size,
        'adapter':adapter.address,'selection':selection.address,
        'state':state_va,'old_entry':0x1446fa810,'old_epilogue':0x1446fc6c0,
        'selection_success':0x1447085db,'selection_failure':0x14470938f,
        'allocator':0x148392770,'copy':0x1488a87e0,
        'map_label':map_label.address,'map_label_continuation':0x143a9bd80,
        'map_label_panic':0x143a9c86a,'map_label_location':0x1493e6498,
        'map_label_fallback_text':0x1493e4ced,
        'request_entry':0x144700e30,'action_entry':0x1447084b0,
        'action_jump_table':0x1494d8370,'stack_probe':0x1488a7a80,
        'slot_query':0x144936a20,'slot_prepare':0x14493afd0,
        'heap_get_iat':0x148c5bbb8,'heap_allocate_iat':0x148c5bba0,'heap_free_iat':0x148c5bbb0,
        'cli_entry':0x14497ac58,'cli_cave':cli_cave.address,
        'world_path_entry':0x143bd9fe0,'world_path_continue':0x143bda160,
        'world_path_guard':world_path_guard.address,
        'request_handoff':0x14470a640,'queue_request':0x1459abe60,'clone_request':0x1430c8c50,
        'unwind_rva':code_rva+unwind_offset
    }
}
if previous_menu:
    metadata['previous_menu_sha256'] = previous_menu['patched_sha256']
    metadata['previous_menu_file_size'] = previous_menu['patched_file_size']
    metadata['previous_menu_patches'] = previous_menu['patches']
metadata['previous_menu_versions']=[
    {'version':item['version'],'sha256':item['patched_sha256'],
     'file_size':item['patched_file_size'],'patches':item['patches']}
    for item in (previous_menu,previous_menu_022,previous_menu_023,previous_menu_024,previous_menu_025) if item
]
(ROOT/'menu-patch-data.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps({'file':str(output),'original_bytes':len(original),'patched_bytes':len(modified),'payload_bytes':len(append),'patch_regions':len(patches),'code_bytes':function_size,'sha256':metadata['patched_sha256']},indent=2))

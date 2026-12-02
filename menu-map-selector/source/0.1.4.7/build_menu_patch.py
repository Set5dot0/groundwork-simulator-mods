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
original_sha256 = '2651a16bac519ed5c8d9838aec82a4d8dc225f092bdadbe17349aa9702e9975d'
if hashlib.sha256(original).hexdigest() != original_sha256:
    raise SystemExit('This builder requires the supported, unmodified Groundwork Simulator 0.1.4.7 game.exe.')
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
capture.emit('48898db8040000').emit('488b8560060000').rel('e9', 0x144aaa61a)
assert len(capture.data) < 64
body = bytearray(capture.data)
body.extend(b'\x90'*(64-len(body)))
body.extend(c_code)
body.extend(b'\x90'*(align(len(body),16)-len(body)))
loader_capture = Code(code_va+len(body))
# The UI setup system creates every page before the update system runs. Keep
# a borrowed copy of the completed catalog header when map discovery finishes.
# Only RAX is scratch; both overwritten MOVs and its final value are replayed.
loader_capture.emit('488b85f0340200').emit('48898530690400')
for frame_offset,state_offset in [(0x234e0,8),(0x234e8,16),(0x234f0,24)]:
    loader_capture.emit('488b85'+struct.pack('<I',frame_offset).hex())
    loader_capture.rel('488905',state_va+state_offset)
loader_capture.rel('488d05',state_va+8).rel('488905',state_va)
loader_capture.rel('48ff05',state_va+32)
loader_capture.emit('488b85f0340200').rel('e9',0x14498482d)
body.extend(loader_capture.data)
# The world-load consumer clones the queued request, then unconditionally
# replaces its first MapPath with the canonical campaign package. Preserve a
# nonempty requested path/source; retain the original fallback for no path.
world_path_guard = Code(code_va+len(body))
world_path_guard.emit('48837d4000').rel('0f85',0x143b80b80)
world_path_guard.emit('4d85e4').rel('0f84',0x143b80a76)
world_path_guard.rel('e9',0x143b80a05)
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
security_directory = optional + 112 + 4 * 8
certificate_offset, certificate_size = struct.unpack_from('<II', original, security_directory)
last_section_raw_end = max(raw + raw_size for _, _, _, raw, raw_size in g.SECTIONS)
assert certificate_offset == last_section_raw_end
assert certificate_offset + certificate_size == len(original)
assert certificate_offset == align(certificate_offset, 512)
code_raw = certificate_offset
state_raw = code_raw + code_raw_size
payload = bytearray(body)
payload.extend(b'\0'*(code_raw_size-len(body)))
payload.extend(b'\0'*512)
final_size = len(original) + len(payload)

adapter = Code(0x144aa45df)
adapter.emit('4c89f1').rel('488b15',state_va)
adapter.rel('48ff05',state_va+40).rel('488915',state_va+48)
adapter.rel('48833d',state_va+40,b'\x01')
first_catalog_store_end = adapter.address+len(adapter.data)+2+7
adapter.emit('7507').rel('488915',state_va+56)
assert adapter.address+len(adapter.data)==first_catalog_store_end
adapter.rel('4c8d05',0x148ec6d90).rel('4c8d0d',0x1493dffc0)
adapter.rel('e8',function_va).rel('e9',0x144aa50f0)
adapter_region_size=0x144aa4621-adapter.address
assert len(adapter.data)<=adapter_region_size
adapter.data.extend(b'\x90'*(adapter_region_size-len(adapter.data)))

selection = Code(0x144ab146d)
selection.emit('4c8b4008').emit('488b8288000000').emit('488b00')
selection.emit('4c3b4010').rel('0f83',0x144ab1c7a)
selection.emit('488b4208').emit('8b481c').emit('488b5010').emit('890a')
selection.emit('488b08').emit('48c70101000000').emit('4c894108')
selection.emit('4889c8').emit('c6818d00000002').rel('e9',0x144ab09db)
selection_size = 0x144ab14be-0x144ab146d
assert len(selection.data) <= selection_size
selection.data.extend(b'\x90'*(selection_size-len(selection.data)))

# The label-refresh system separately indexes a one-element campaign array.
# Its bounds panic is the location from the user's failed v0.2.3 startup.
# Resolve this row's catalog index directly, then reuse the game's existing
# title clone/write path. Preserve R11 and restore R12 as the native path expects.
map_label = Code(0x143dd1710)
map_label.emit('498b08').emit('488b4518').emit('4c8ba5e0010000')
map_label.emit('4885c0').rel('0f84',0x143dd18c3)
map_label.emit('483b4810').rel('0f83',0x143dd18c3)
map_label.emit('488b4008').emit('4885c0').rel('0f84',0x143dd18c3)
map_label.emit('486bc950').rel('e9',0x143dd178c)
map_label_region_size = 0x143dd178c-map_label.address
assert len(map_label.data) <= map_label_region_size
map_label.data.extend(b'\x90'*(map_label_region_size-len(map_label.data)))

patches = []
def patch(off, value, purpose):
    before = original[off:off+len(value)]
    assert len(before) == len(value)
    patches.append({'offset':off,'original':before.hex().upper(),'patched':value.hex().upper(),'purpose':purpose})
def patch32(off,value,purpose): patch(off,struct.pack('<I',value),purpose)
def patch_code(address,value,purpose): patch(g.offset(address),bytes(value),purpose)

filter_code = Code(0x144984c08).rel('e9',0x144984c74).data
filter_code.extend(b'\x90'*(0x144984c2f-0x144984c08-len(filter_code)))
patch_code(0x144984c08,filter_code,'Keep extension/manifest validation and scan all map filenames')
patch_code(0x144aa45df,adapter.data,'Build the Choose a Map page from the loaded map catalog')
patch_code(0x144ab146d,selection.data,'Select the clicked map index and continue to difficulty selection')
entry_capture = Code(0x144aaa60c).rel('e9',code_va).data
entry_capture.extend(b'\x90'*(14-len(entry_capture)))
patch_code(0x144aaa60c,entry_capture,'Capture the live map catalog before routing any menu page')
loader_hook=Code(0x14498481f).rel('e9',loader_capture.address).data
loader_hook.extend(b'\x90'*(14-len(loader_hook)))
patch_code(0x14498481f,loader_hook,'Seed map-catalog data when discovery finishes, before startup creates menu pages')
patch_code(map_label.address,map_label.data,'Refresh each map label by catalog index instead of the one-map campaign array')
# The fresh-game request builder had its own campaign slot check and slug
# search. Keep its error, save-slot and path-clone logic, but choose the actual
# catalog entry. The separate saved-game path resolver remains unchanged.
request_route=Code(0x144aa9659).rel('e9',0x144aa9937).data
request_route.extend(b'\x90'*(0x144aa9664-0x144aa9659-len(request_route)))
patch_code(0x144aa9659,request_route,'Route fresh-game map selection through the catalog-index lookup')
request_lookup=Code(0x144aa9937)
request_lookup.emit('488b4208').emit('4839f8').rel('0f83',0x144aa9664)
request_lookup.emit('4d85e4').rel('0f84',0x144aa9664)
request_lookup.emit('486bf850').rel('e9',0x144aa998c)
request_lookup.data.extend(b'\x90'*(0x144aa998c-request_lookup.address-len(request_lookup.data)))
patch_code(request_lookup.address,request_lookup.data,'Launch the selected catalog map, preserving its package path and source')
world_path_hook=Code(0x143b80a00).rel('e9',world_path_guard.address).data
assert len(world_path_hook)==5
patch_code(0x143b80a00,world_path_hook,'Keep the queued map path/source in the world loader instead of replacing it with main-map')

patch(g.PE+6,struct.pack('<H',8),'Add code and writable state sections')
patch32(optional+4,struct.unpack_from('<I',original,optional+4)[0]+code_raw_size,'Update executable code size')
patch32(optional+8,struct.unpack_from('<I',original,optional+8)[0]+512,'Update initialized data size')
patch32(optional+56,state_rva+4096,'Update mapped image size')
patch32(security_directory, certificate_offset + len(payload), 'Keep the original certificate data at the end of the file')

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
    assert off + len(after) <= certificate_offset
    assert modified[off:off+len(before)]==before
    assert all(off+len(after)<=a or off>=z for a,z in ranges)
    ranges.append((off,off+len(after)))
    modified[off:off+len(after)]=after
modified[certificate_offset:certificate_offset] = payload
assert len(modified) == final_size

# The published executable has a PE checksum. Recompute it for the new
# layout. This checksum is separate from the publisher's Authenticode signature.
checksum_offset = optional + 64
previous_checksum = struct.unpack_from('<I', modified, checksum_offset)[0]
word_sum = sum(memoryview(modified).cast('H'))
word_sum -= (previous_checksum & 0xffff) + (previous_checksum >> 16)
word_sum = (word_sum & 0xffff) + (word_sum >> 16)
word_sum = (word_sum & 0xffff) + (word_sum >> 16)
checksum = (word_sum & 0xffff) + len(modified)
patch32(checksum_offset, checksum, 'Update the PE checksum for the modified file')
struct.pack_into('<I', modified, checksum_offset, checksum)
output = ROOT/'game-menu-test.exe'
output.write_bytes(modified)
(ROOT/'menu-payload.bin').write_bytes(payload)
metadata = {
    'version':'0.3.2',
    'game_build':'0.1.4.7',
    'original_sha256':original_sha256,
    'patched_sha256':hashlib.sha256(modified).hexdigest(),
    'file_size':len(original),'patched_file_size':len(modified),
    'payload_file':'menu-payload.bin','payload_sha256':hashlib.sha256(payload).hexdigest(),
    'payload_offset':certificate_offset,
    'patches':patches,
    'test_addresses':{
        'capture':code_va,'capture_entry':0x144aaa60c,'capture_continuation':0x144aaa61a,
        'loader_capture':loader_capture.address,'loader_entry':0x14498481f,'loader_continuation':0x14498482d,
        'menu_jump_table':0x14a1c4488,
        'menu_build':function_va,'menu_build_size':function_size,
        'adapter':adapter.address,'selection':selection.address,
        'state':state_va,'old_entry':0x144aa3240,'old_epilogue':0x144aa50f0,
        'selection_success':0x144ab09db,'selection_failure':0x144ab1c7a,
        'allocator':0x148ec6d90,'copy':0x1493dffc0,
        'map_label':map_label.address,'map_label_continuation':0x143dd2f00,
        'map_label_panic':0x143dd39eb,'map_label_location':0x14a0af960,
        'map_label_fallback_text':0x14a0ae065,
        'request_entry':0x144aa9600,'action_entry':0x144ab08b0,
        'action_jump_table':0x14a1c4750,'stack_probe':0x1493df260,
        'slot_query':0x144d5d4c0,'slot_prepare':0x144d617a0,
        'heap_get_iat':0x1497e2c00,'heap_allocate_iat':0x1497e2be8,'heap_free_iat':0x1497e2bf8,
        'world_path_entry':0x143b80a00,'world_path_continue':0x143b80b80,
        'world_path_guard':world_path_guard.address,
        'request_handoff':0x144ab30f0,'queue_request':0x1460ee7f0,'clone_request':0x1430f31e0,
        'unwind_rva':code_rva+unwind_offset
    }
}
(ROOT/'menu-patch-data.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps({'file':str(output),'original_bytes':len(original),'patched_bytes':len(modified),'payload_bytes':len(payload),'patch_regions':len(patches),'code_bytes':function_size,'sha256':metadata['patched_sha256']},indent=2))

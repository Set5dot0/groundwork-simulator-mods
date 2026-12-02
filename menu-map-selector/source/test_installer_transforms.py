"""Verify shipped byte transforms; this does not execute Windows PowerShell."""
from pathlib import Path
import hashlib,json,struct

ROOT=Path(__file__).resolve().parent
original_path=ROOT/'game.exe'
if not original_path.exists():original_path=ROOT.parent/'game.exe'
original=original_path.read_bytes()
spec=json.loads((ROOT/'menu-patch-data.json').read_text())
payload=(ROOT/spec['payload_file']).read_bytes()
sha=lambda value:hashlib.sha256(value).hexdigest()
assert sha(original)==spec['original_sha256']
assert sha(payload)==spec['payload_sha256']
assert len(original)==spec['file_size']

def transform(data,patches,reverse=False):
    result=bytearray(data)
    ranges=[]
    for item in patches:
        start=item['offset']
        before=bytes.fromhex(item['patched' if reverse else 'original'])
        after=bytes.fromhex(item['original' if reverse else 'patched'])
        end=start+len(before)
        assert len(before)==len(after) and 0<=start<=end<=len(result)
        assert all(end<=a or start>=z for a,z in ranges)
        assert result[start:end]==before
        result[start:end]=after
        ranges.append((start,end))
    return result

patched=transform(original,spec['patches'])+payload
assert len(patched)==spec['patched_file_size']
assert sha(patched)==spec['patched_sha256']
assert (ROOT/'game-menu-test.exe').read_bytes()==patched
cli_path=ROOT/'previous-cli-patch-data.json'
if not cli_path.exists():cli_path=ROOT.parent/'map_cli_patch_metadata.json'
cli=json.loads(cli_path.read_text())
inputs=[('original',bytearray(original),[]),
        ('CLI-only',transform(original,cli['patches']),cli['patches'])]
assert sha(inputs[1][1])==spec['prior_patch_sha256']
previous_by_hash={}
for path in ROOT.glob('previous-menu-*.json'):
    old_spec=json.loads(path.read_text())
    previous_by_hash[old_spec['patched_sha256']]=path.with_name(path.stem+'-payload.bin')
for item in spec['previous_menu_versions']:
    old_payload=previous_by_hash[item['sha256']].read_bytes()
    old=transform(original,item['patches'])+old_payload
    assert len(old)==item['file_size'] and sha(old)==item['sha256']
    inputs.append((item['version'],old,item['patches']))
for label,input_bytes,undo in inputs:
    restored=transform(input_bytes[:spec['file_size']],undo,reverse=True)
    assert sha(restored)==spec['original_sha256']
    upgraded=transform(restored,spec['patches'])+payload
    assert sha(upgraded)==spec['patched_sha256']
    print(f'PASS: {label} -> {spec["version"]} -> verified original backup bytes')
restored=transform(patched[:spec['file_size']],spec['patches'],reverse=True)
assert sha(restored)==spec['original_sha256']
pe=struct.unpack_from('<I',patched,0x3c)[0];opt=pe+24
table=opt+struct.unpack_from('<H',patched,pe+20)[0]
assert struct.unpack_from('<H',patched,pe+6)[0]==8
sections={}
for i in range(8):
    p=table+40*i
    sections[bytes(patched[p:p+8]).rstrip(b'\0').decode()]=struct.unpack_from('<IIIIIIHHI',patched,p+8)
assert sections['.gwmap'][-1]==0x60000020
assert sections['.gwstate'][-1]==0xC0000040
assert sections['.gwstate'][0]==64
assert struct.unpack_from('<I',patched,opt+56)[0]==sections['.gwstate'][1]+4096
pdata=sections['.pdata']
assert struct.unpack_from('<II',patched,opt+112+3*8)==(pdata[1],pdata[0])
entry=struct.unpack_from('<III',patched,pdata[3]+pdata[0]-12)
assert entry==(spec['test_addresses']['menu_build']-0x140000000,
               spec['test_addresses']['menu_build']-0x140000000+spec['test_addresses']['menu_build_size'],
               spec['test_addresses']['unwind_rva'])
print('PASS: patch bounds/nonoverlap, all supported upgrade hashes, inverse restoration, PE section protections/image size and builder unwind entry')

# A stale original image-base relocation inside a replaced instruction would
# corrupt new code when Windows loads at a different address.
reloc_rva,reloc_size=struct.unpack_from('<II',patched,opt+112+5*8)
base=struct.unpack_from('<Q',patched,opt+24)[0]
def file_offset(rva):
    for values in sections.values():
        _,section_rva,rawsize,raw,*_=values
        if section_rva<=rva<section_rva+rawsize:return raw+rva-section_rva
    raise ValueError(hex(rva))
cursor=file_offset(reloc_rva);reloc_end=cursor+reloc_size;relocations=0
while cursor<reloc_end:
    page,size=struct.unpack_from('<II',patched,cursor)
    assert size>=8 and size%2==0 and cursor+size<=reloc_end
    for p in range(cursor+8,cursor+size,2):
        item=struct.unpack_from('<H',patched,p)[0]
        kind=item>>12
        if kind==0:continue
        assert kind==10
        offset=file_offset(page+(item&0xfff));relocations+=1
        assert all(offset+8<=patch['offset'] or offset>=patch['offset']+len(bytes.fromhex(patch['patched']))
                   for patch in spec['patches']),hex(base+page+(item&0xfff))
    cursor+=size
assert cursor==reloc_end
print(f'PASS: {relocations} original image-base relocations do not overlap any replaced bytes')

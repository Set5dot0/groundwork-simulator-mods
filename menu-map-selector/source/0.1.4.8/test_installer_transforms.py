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
payload_offset=spec['payload_offset']
assert 0 <= payload_offset <= len(original)

def transform(data,patches,reverse=False):
    result=bytearray(data)
    ranges=[]
    for item in patches:
        start=item['offset']
        before=bytes.fromhex(item['patched' if reverse else 'original'])
        after=bytes.fromhex(item['original' if reverse else 'patched'])
        end=start+len(before)
        assert len(before)==len(after) and 0<=start<=end<=payload_offset
        assert all(end<=a or start>=z for a,z in ranges)
        assert result[start:end]==before
        result[start:end]=after
        ranges.append((start,end))
    return result

def apply(data):
    result=transform(data,spec['patches'])
    result[payload_offset:payload_offset]=payload
    return result

patched=apply(original)
assert len(patched)==spec['patched_file_size']
assert sha(patched)==spec['patched_sha256']
assert (ROOT/'game-menu-test.exe').read_bytes()==patched
without_payload=patched[:payload_offset]+patched[payload_offset+len(payload):]
restored=transform(without_payload,spec['patches'],reverse=True)
assert sha(restored)==spec['original_sha256']
assert restored==original
assert apply(restored)==patched
print('PASS: clean 0.1.4.8 image patches, restores byte-for-byte, and re-patches to the same hash')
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
assert sections['.gwmap'][3]==payload_offset
assert sections['.gwstate'][3]+sections['.gwstate'][2]==payload_offset+len(payload)
security_directory=opt+112+4*8
original_cert, cert_size=struct.unpack_from('<II',original,security_directory)
patched_cert, patched_cert_size=struct.unpack_from('<II',patched,security_directory)
assert original_cert==payload_offset
assert patched_cert==payload_offset+len(payload)
assert patched_cert_size==cert_size==len(original)-original_cert
assert patched_cert+cert_size==len(patched)
assert patched[patched_cert:]==original[original_cert:]

# The PE checksum uses little-endian 16-bit words, treats its own field as
# zero, and adds the full file length after folding carries.
def check_pe_checksum(image):
    checksum_offset=opt+64
    words=memoryview(image).cast('H')
    total=sum(words[:checksum_offset//2])+sum(words[checksum_offset//2+2:])
    while total>>16:
        total=(total&0xffff)+(total>>16)
    assert total+len(image)==struct.unpack_from('<I',image,checksum_offset)[0]

check_pe_checksum(original)
check_pe_checksum(patched)
print('PASS: original certificate bytes remain at EOF and PE checksums match both files')
assert struct.unpack_from('<I',patched,opt+56)[0]==sections['.gwstate'][1]+4096
pdata=sections['.pdata']
assert struct.unpack_from('<II',patched,opt+112+3*8)==(pdata[1],pdata[0])
entry=struct.unpack_from('<III',patched,pdata[3]+pdata[0]-12)
assert entry==(spec['test_addresses']['menu_build']-0x140000000,
               spec['test_addresses']['menu_build']-0x140000000+spec['test_addresses']['menu_build_size'],
               spec['test_addresses']['unwind_rva'])
print('PASS: patch bounds/nonoverlap, inverse restoration, PE section protections/image size and builder unwind entry')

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

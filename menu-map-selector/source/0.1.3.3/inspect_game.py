from pathlib import Path
import struct, bisect, re, subprocess

GAME = Path(__file__).with_name('game.exe')
DATA = GAME.read_bytes()
PE = struct.unpack_from('<I', DATA, 0x3c)[0]
OPT = PE + 24
BASE = struct.unpack_from('<Q', DATA, OPT + 24)[0]
SECTIONS = []
for i in range(struct.unpack_from('<H', DATA, PE + 6)[0]):
    p = OPT + struct.unpack_from('<H', DATA, PE + 20)[0] + i * 40
    name = DATA[p:p+8].rstrip(b'\0').decode()
    size, rva, rawsize, raw = struct.unpack_from('<IIII', DATA, p + 8)
    SECTIONS.append((name, rva, size, raw, rawsize))

def va(off):
    for name, rva, size, raw, rawsize in SECTIONS:
        if raw <= off < raw + rawsize:
            return BASE + rva + off - raw
    raise ValueError(hex(off))

def offset(address):
    for name, rva, size, raw, rawsize in SECTIONS:
        if BASE + rva <= address < BASE + rva + rawsize:
            return address - BASE - rva + raw
    raise ValueError(hex(address))

PDATA = next(s for s in SECTIONS if s[0] == '.pdata')
FUNCTIONS = [struct.unpack_from('<III', DATA, p) for p in range(PDATA[3], PDATA[3]+PDATA[2], 12)]
STARTS = [f[0] for f in FUNCTIONS]

def function(address):
    i = bisect.bisect_right(STARTS, address - BASE) - 1
    start, end, unwind = FUNCTIONS[i]
    return BASE + start, BASE + end

def disasm(start, end=None):
    if end is None:
        start, end = function(start)
    out = subprocess.run(['objdump', '-d', '-Mintel', '--start-address='+hex(start), '--stop-address='+hex(end), str(GAME)], capture_output=True, text=True)
    return out.stdout

def xrefs(target_start, target_end=None):
    if target_end is None:
        target_end = target_start + 1
    sec = next(s for s in SECTIONS if s[0] == '.text')
    found = []
    for m in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}', DATA[sec[3]:sec[3]+sec[2]]):
        pos = sec[3] + m.start()
        address = va(pos)
        dest = address + 7 + struct.unpack_from('<i', DATA, pos+3)[0]
        if target_start <= dest < target_end:
            found.append((address, dest))
    return found

def strings(start, end, minimum=5):
    return [(start+m.start(),m.group().decode('ascii')) for m in re.finditer(rb'[\x20-\x7e]{'+str(minimum).encode()+rb',}',DATA[start:end])]

if __name__ == '__main__':
    import sys
    for address in sys.argv[1:]:
        print(disasm(int(address, 0)))

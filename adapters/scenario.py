"""EX1-specific geometry fixture, synthetic boundary forcing in SI."""
import math
def scenario(path):
    blocks=path.read_text(encoding='ascii').split('Type RM Length L Ch R =')[1:]
    if len(blocks)!=10:raise ValueError('Expected ten EX1 cross sections')
    lines=['120 60 3 6 0 7 1']
    for i,b in enumerate(blocks):
        if i in (0,3,6):lines.append('2 3' if i<6 else '-1 4')
        dx=float(b.splitlines()[0].split(',')[3])*.3048
        coords=b.split('#Sta/Elev=')[1].split('#Mann=')[0].split()
        if coords[0]!='8' or len(coords)!=17:raise ValueError('EX1 geometry changed')
        xy=[float(t)*.3048 for t in coords[1:]]
        lines.append(f'{dx} {min(xy[1::2])} .04 0 23.2 0 8 '+' '.join(map(str,xy)))
    for i in range(121):
        pulse=math.sin(math.pi*i/120)**2
        lines.append(f'{2*pulse} 0 {8*pulse} 0 0 {23.2+.15*pulse}')
    return '\n'.join(lines)


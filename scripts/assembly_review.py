"""Number through-hole pads in front and mirrored-back KiCad assembly SVGs."""
import math
import re
from sexpr import parse, node, nodes


def annotate(board_path, doc, width, viewbox):
    board = parse(board_path.read_text())
    vx,vy,vw,vh = viewbox
    for side in ('top','back'):
        path = doc / ('assembly-' + side + '.svg')
        s = path.read_text()
        s = re.sub(r'width="[^"]+" height="[^"]+" viewBox="[^"]+"',
                   f'width="{vw}mm" height="{vh}mm" viewBox="{vx} {vy} {vw} {vh}"', s, count=1)
        # The raw export uses front coordinates for BOTH sides. Mirror its
        # complete native drawing once for a physical back view. Pad numbers
        # below get mirrored positions but remain readable, ordinary text.
        if side == 'back' and 'id="physical-back-view"' not in s:
            start = s.index('>',s.index('<svg')) + 1
            s = s[:start] + f'<g id="physical-back-view" transform="translate({width} 0) scale(-1 1)">' + s[start:]
            s = s.replace('</svg>','</g></svg>')
        s = re.sub(r'<g id="assembly-pad-numbers">.*?</g>','',s,flags=re.S)
        labels = ['<g id="assembly-pad-numbers">']
        for f in nodes(board,'footprint'):
            at = node(f,'at'); x,y = map(float,at[1:3]); a = math.radians(float(at[3]) if len(at)>3 else 0)
            for pad in nodes(f,'pad'):
                if not pad[1]: continue
                px,py = map(float,node(pad,'at')[1:3])
                xx = x+px*math.cos(a)+py*math.sin(a)-50
                yy = y-px*math.sin(a)+py*math.cos(a)-50
                if side == 'back': xx = width-xx
                if pad[3] == 'rect':
                    labels.append(f'<rect x="{xx-.65:.4f}" y="{yy-.65:.4f}" width="1.3" height="1.3" fill="white" stroke="black" stroke-width=".08"/>')
                else:
                    labels.append(f'<circle cx="{xx:.4f}" cy="{yy:.4f}" r=".61" fill="white" stroke="black" stroke-width=".06"/>')
                labels.append(f'<text x="{xx:.4f}" y="{yy+.22:.4f}" text-anchor="middle" font-family="sans-serif" font-size=".63" font-weight="bold" fill="black">{pad[1]}</text>')
        title = 'FRONT - components / J1 on opposite side' if side=='top' else 'BACK - fit J1 here / J1 edge at top'
        labels.append(f'<text x="{width/2}" y="{vy+2.5}" text-anchor="middle" font-family="sans-serif" font-size="1.3" fill="black">{title}</text></g>')
        start = s.index('>',s.index('<svg')) + 1
        if 'id="assembly-paper"' not in s:
            s = s[:start] + f'<rect id="assembly-paper" x="{vx}" y="{vy}" width="{vw}" height="{vh}" fill="white"/>' + s[start:]
        s = s.replace('</svg>','\n'.join(labels)+'\n</svg>')
        path.write_text('\n'.join(line.rstrip() for line in s.splitlines())+'\n')

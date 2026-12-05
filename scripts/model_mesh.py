from pathlib import Path
class Mesh:
    def __init__(self,title):self.lines=['#VRML V2.0 utf8','# '+title,'# Original generated visualization, dimensions in KiCad VRML units (2.54 mm).']
    def box(self,x,y,z,dx,dy,dz,color):
        pts=[((x+sx*dx/2)/2.54,(y+sy*dy/2)/2.54,(z+sz*dz/2)/2.54) for sx,sy,sz in
             [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]
        coords=', '.join(' '.join(f'{n:.6f}' for n in p) for p in pts)
        self.lines.append(f'Shape {{ appearance Appearance {{ material Material {{ diffuseColor {color} specularColor .2 .2 .2 shininess .3 }} }} geometry IndexedFaceSet {{ solid FALSE coord Coordinate {{ point [{coords}] }} coordIndex [0,3,2,1,-1,4,5,6,7,-1,0,1,5,4,-1,3,7,6,2,-1,0,4,7,3,-1,1,2,6,5,-1] }} }}')
    def header(self,points):
        for x,y in points:
            self.box(x,y,4.25,2.5,2.5,8.5,'.04 .045 .05') # female socket
            self.box(x,y,-1.5,.64,.64,3,'.72 .73 .75')
            self.box(x,y,9.77,2.5,2.5,2.54,'.035 .04 .045') # module male spacer
            self.box(x,y,10.25,.64,.64,5.5,'.85 .67 .25')

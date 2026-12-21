from PIL import Image, ImageDraw

def line_icon(name, color, size=20):
    """Small, consistent outline icons for navigation."""
    scale=4
    im=Image.new("RGBA",(24*scale,24*scale),(0,0,0,0))
    d=ImageDraw.Draw(im)
    def line(points):
        d.line([(x*scale,y*scale) for x,y in points],fill=color,width=7,joint="curve")
    def ellipse(b):
        d.ellipse(tuple(int(v*scale) for v in b),outline=color,width=7)
    def rect(b,r=2):
        d.rounded_rectangle(tuple(int(v*scale) for v in b),radius=r*scale,outline=color,width=7)
    if name=="settings":
        for y,x in ((6,9),(12,15),(18,10)):
            line([(3,y),(x-2,y)]); ellipse((x-2,y-2,x+2,y+2)); line([(x+2,y),(21,y)])
    elif name=="source":
        rect((3,5,21,19),3); line([(4,9),(9,9),(12,13),(16,13),(20,9)])
    elif name=="target":
        rect((3,5,21,19),3); line([(8,12),(16,12)]); line([(13,9),(16,12),(13,15)])
    elif name=="options":
        for y in (6,12,18):
            ellipse((3,y-1.5,6,y+1.5)); line([(10,y),(21,y)])
    elif name=="review":
        ellipse((3,3,21,21)); line([(8,12),(11,15),(16,9)])
    return im.resize((size,size),Image.Resampling.LANCZOS)

def make_mark(size=256):
    """Render the same mark for the window, sidebar and Windows icon."""
    n=512
    im=Image.new("RGBA",(n,n),(0,0,0,0))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((12,12,500,500),radius=112,fill="#24234B")
    d.rounded_rectangle((25,25,487,487),radius=100,fill="#6555E8")
    # Two overlapping chat panels.
    d.rounded_rectangle((96,112,332,300),radius=48,fill="#AFA6FF")
    d.polygon([(124,267),(124,330),(186,278)],fill="#AFA6FF")
    d.rounded_rectangle((181,191,416,371),radius=48,fill="#FFFFFF")
    d.polygon([(336,346),(384,398),(384,340)],fill="#FFFFFF")
    for y,end in ((237,368),(269,347),(301,313)):
        d.rounded_rectangle((219,y,end,y+12),radius=6,fill="#6555E8")
    return im.resize((size,size),Image.Resampling.LANCZOS)

if __name__=="__main__":
    make_mark().save("app.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])

"""Illustrative compression in a transport case; not a computed FEM response."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

ASSETS=Path(__file__).resolve().parent/'presentation/assets'
ASSETS.mkdir(parents=True,exist_ok=True)
W,H=1080,710
NAVY='#183847';TEAL='#007F83';PALE='#D9EEEA';GREY='#E7ECEE'
font_path=Path('C:/Windows/Fonts/segoeui.ttf')
if not font_path.exists():
    import matplotlib
    font_path=Path(matplotlib.get_data_path())/'fonts/ttf/DejaVuSans.ttf'
font=ImageFont.truetype(str(font_path),26)
small=ImageFont.truetype(str(font_path),22)

def frame(compression):
    im=Image.new('RGB',(W,H),'white');d=ImageDraw.Draw(im)
    # A sectioned transport case and a stationary base orient the user story.
    d.rounded_rectangle((72,175,1008,606),radius=35,fill=GREY,outline=NAVY,width=5)
    d.rounded_rectangle((102,193,978,565),radius=24,fill='white')
    d.rounded_rectangle((430,606,650,641),radius=12,fill=NAVY)
    d.rounded_rectangle((452,606,628,627),radius=7,fill='white')
    top=399+compression
    d.rounded_rectangle((127,top,953,556),radius=10,fill=PALE,outline=TEAL,width=4)
    # Repeating waves are an illustrative cellular insert, not a TPMS mesh.
    height=556-top
    for band in range(4):
        points=[]
        for x in range(133,949,4):
            y=top+height*(.15+band*.235+.075*math.sin((x-133)*math.pi/83+band*.9))
            points.append((x,y))
        d.line(points,fill=TEAL,width=4)
    for x in range(160,944,92):
        points=[(x+14*math.sin(t*math.pi/15),top+height*t/60) for t in range(61)]
        d.line(points,fill=TEAL,width=3)
    # Generic portable measurement instrument; no product identity implied.
    y=230+compression
    d.rounded_rectangle((318,y,763,y+163),radius=18,fill='#C6D0D6',outline=NAVY,width=5)
    d.rounded_rectangle((345,y+28,564,y+121),radius=8,fill=NAVY)
    d.rounded_rectangle((362,y+42,546,y+99),radius=4,fill='#A7DBCD')
    d.line([(375,y+76),(402,y+76),(411,y+61),(424,y+85),(437,y+68),(462,y+68),(471,y+78),(535,y+78)],fill=TEAL,width=4)
    for x in (612,705):
        d.ellipse((x-23,y+48,x+23,y+94),fill='white',outline=NAVY,width=4)
        d.line((x,y+71,x+12,y+56),fill=NAVY,width=4)
    d.rounded_rectangle((606,y+121,726,y+138),radius=5,fill=NAVY)
    # Labels stay still while the instrument and insert show the mechanism.
    d.text((76,45),'Transport case with a protective insert',fill=NAVY,font=font)
    d.text((740,111),'Delicate instrument',fill=NAVY,font=small)
    d.line((833,145,773,y+29),fill='#58707B',width=2)
    d.text((95,662),'PLA lattice insert',fill=TEAL,font=font)
    d.line((250,650,270,top+height*.75),fill=TEAL,width=2)
    d.text((705,662),'Fixed outer case',fill='#58707B',font=small)
    d.line((871,649,948,602),fill='#58707B',width=2)
    # A motion arrow supplies direction, without implying a measured load.
    d.line((540,123,540,198),fill=TEAL,width=5)
    d.polygon([(527,183),(553,183),(540,203)],fill=TEAL)
    return im

frames=[]
for i in range(90):
    phase=i/89
    amount=0 if phase<.18 or phase>.85 else 52*math.sin(math.pi*(phase-.18)/.67)**2
    frames.append(frame(amount))
frames[0].save(ASSETS/'protective_insert_story.png')
frames[0].save(ASSETS/'protective_insert_story.gif',save_all=True,append_images=frames[1:],duration=70,loop=0,disposal=2,optimize=True)
print('Created illustrative GIF and static poster:',ASSETS)

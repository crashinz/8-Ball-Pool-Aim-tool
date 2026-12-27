"""Mux saved JPEGs into a timed MJPEG AVI without a second video encode."""
import struct
import json
from pathlib import Path


def chunk(tag, data):
    return tag + struct.pack('<I', len(data)) + data + b'\0' * (len(data) % 2)


def write_playback(folder, rows, fps=30):
    import cv2
    folder = Path(folder)
    first = cv2.imread(str(folder / rows[0]['frame']))
    if first is None:
        raise OSError('First saved frame could not be read')
    height, width = first.shape[:2]
    origin = rows[0].get('capture_elapsed', rows[0]['elapsed'])
    frames = []
    for i, row in enumerate(rows):
        next_row = rows[i + 1] if i + 1 < len(rows) else None
        end = (next_row.get('capture_elapsed', next_row['elapsed']) if next_row else
               row.get('capture_elapsed', row['elapsed']) + 1 / fps)
        target = max(0, round((end - origin) * fps))
        if target > 65 * fps:
            raise ValueError('Playback exceeds recording time limit')
        frames.extend([row['frame']] * max(0, target - len(frames)))
    largest = max((folder / row['frame']).stat().st_size for row in rows)
    avih = struct.pack('<14I', round(1e6 / fps), largest * fps, 0, 0x10,
                       len(frames), 0, 1, largest, width, height, 0, 0, 0, 0)
    strh = struct.pack('<4s4sIHHIIIIIIIIhhhh', b'vids', b'MJPG', 0, 0, 0,
                       0, 1, fps, 0, len(frames), largest, 0xffffffff, 0,
                       0, 0, width, height)
    strf = struct.pack('<IiiHH4sIiiII', 40, width, height, 1, 24, b'MJPG',
                       width * height * 3, 0, 0, 0, 0)
    headers = chunk(b'LIST', b'hdrl' + chunk(b'avih', avih) +
                    chunk(b'LIST', b'strl' + chunk(b'strh', strh) + chunk(b'strf', strf)))
    with (folder / 'test.avi').open('wb') as output:
        output.write(b'RIFF\0\0\0\0AVI ' + headers)
        movi = output.tell()
        output.write(b'LIST\0\0\0\0movi')
        index = bytearray()
        previous = None
        for name in frames:
            if name != previous:
                data = (folder / name).read_bytes()
                previous = name
            offset = output.tell() - (movi + 8)
            index.extend(struct.pack('<4sIII', b'00dc', 0x10, offset, len(data)))
            output.write(chunk(b'00dc', data))
            if output.tell() > 2_000_000_000:
                raise ValueError('Playback exceeds AVI size limit; raw frames retained')
        end_movi = output.tell()
        output.write(chunk(b'idx1', index))
        end = output.tell()
        output.seek(movi + 4)
        output.write(struct.pack('<I', end_movi - movi - 8))
        output.seek(4)
        output.write(struct.pack('<I', end - 8))
    return dict(frames=len(frames), fps=fps, seconds=len(frames) / fps,
                kind='Raw JPEG playback; timing gaps repeated; diagnostics in timeline.jsonl')


def write_review(folder, rows):
    """Local frame viewer restores estimates without slowing game capture."""
    keys=('frame','elapsed','capture_elapsed','crop','ratio','cue','aim','ghost',
          'balls','radius','paths','percent','active','target_power','app_spin','practice_setup',
          'power_source','visible_percent','mouse_percent','power_target_ready','display_mode','displayed_power','preview_updating')
    data=json.dumps([{k:r[k] for k in keys if k in r} for r in rows]).replace('<','\\u003c')
    html='''<!doctype html><meta charset="utf-8"><title>Shot review</title>
<style>body{margin:16px;background:#111b25;color:#ecf4ff;font:16px system-ui}button,input{margin:8px}canvas{width:100%;max-height:82vh;object-fit:contain}#info{min-height:2em}input[type=range]{width:50%}</style>
<h2>Local shot review</h2><button id="play">Play</button><button id="back">Previous frame</button><button id="next">Next frame</button>
<input id="seek" type="range" min="0" value="0"><label><input id="lines" type="checkbox" checked>Show app estimates</label>
<div id="info"></div><canvas id="view"></canvas>
<p>Power and spin text describe the app estimate. Inspect the game's visible cue and spin control to confirm the real shot. Playback uses the original saved frames, without a duplicate video file. No upload or network connection.</p>
<script>const rows=DATA, canvas=document.getElementById('view'),ctx=canvas.getContext('2d'),seek=document.getElementById('seek'),lines=document.getElementById('lines'),info=document.getElementById('info'),button=document.getElementById('play');
let index=0,running=false,timer,request=0;seek.max=rows.length-1;
function draw(){let r=rows[index],token=++request;seek.value=index;let img=new Image();img.onload=()=>{if(token!==request)return;canvas.width=img.width;canvas.height=img.height;ctx.drawImage(img,0,0);if(!lines.checked)return;
let point=p=>[p[0]*r.ratio-r.crop[0],p[1]*r.ratio-r.crop[1]];function path(points,color){if(points.length<2)return;ctx.strokeStyle=color;ctx.lineWidth=2;ctx.beginPath();points.map(point).forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.stroke()}
for(let p of r.paths||[]){ctx.setLineDash(p.uncertain?[3,5]:[]);path(p.points,`rgb(${p.bgr[2]},${p.bgr[1]},${p.bgr[0]})`)}ctx.setLineDash([]);
if(!r.display_mode&&r.cue&&r.aim&&!(r.paths||[]).length)path([r.cue,r.aim],'#50ffff');if(r.cue&&r.ghost)path([r.cue,r.ghost],'#76ff91');
for(let [p,n] of r.balls||[]){p=point(p);ctx.strokeStyle='#f5dc64';ctx.beginPath();ctx.arc(...p,(r.radius||9)*r.ratio,0,Math.PI*2);ctx.stroke();ctx.fillStyle='#f5dc64';ctx.font='14px sans-serif';ctx.fillText(n===0?'Cue':n??'?',p[0]+12,p[1]-10)}};img.src=r.frame;
info.textContent=`${(r.capture_elapsed??r.elapsed).toFixed(3)} s | Frame ${index+1}/${rows.length} | View: ${r.display_mode??'legacy preview'}${r.preview_updating?' (updating)':''} | Shown estimate: ${r.displayed_power==null?'none':r.displayed_power.toFixed(1)+'%'} | Pull: ${r.percent==null?'unmeasured':r.percent.toFixed(1)+'%'} (${r.power_source??'source not recorded'}) | Target: ${r.target_power??'?'}% (${r.power_target_ready?'confirmed by held cue':'unconfirmed'}) | App spin: ${(r.app_spin||[]).join(', ')}`;}
function stop(){running=false;clearTimeout(timer);button.textContent='Play'}function step(){if(!running)return;if(index>=rows.length-1){stop();return}let a=rows[index],b=rows[index+1],delay=1000*((b.capture_elapsed??b.elapsed)-(a.capture_elapsed??a.elapsed));timer=setTimeout(()=>{index++;draw();step()},Math.max(1,delay))}
button.onclick=()=>{if(running){stop();return}if(index===rows.length-1)index=0;running=true;button.textContent='Pause';draw();step()};seek.oninput=()=>{stop();index=+seek.value;draw()};lines.onchange=draw;
document.getElementById('back').onclick=()=>{stop();index=Math.max(0,index-1);draw()};document.getElementById('next').onclick=()=>{stop();index=Math.min(rows.length-1,index+1);draw()};draw();</script>'''
    (Path(folder)/'review.html').write_text(html.replace('DATA',data),encoding='utf-8')

"""Render the original 90-bar instrumental for Continuum. Python, numpy, scipy, av."""
from pathlib import Path
import av
import numpy as np
from scipy.signal import butter, sosfilt

RATE = 48000
out = np.zeros((2, 180 * RATE), dtype=np.float32)
rng = np.random.default_rng(369)
pi = np.pi
def timeline(sec):
    return np.arange(round(RATE * sec)) / RATE
def add(start, y, gain, pan=0):
    i = round(start * RATE)
    n = min(len(y), out.shape[1] - i)
    if n <= 0:
        return
    for ch, factor in enumerate([1 - pan, 1 + pan]):
        out[ch, i:i+n] += (gain * np.sqrt(factor)) * y[:n]
def env(t, rise, fall):
    return np.minimum(1, t / rise) * np.clip((t[-1]-t) / fall, 0, 1)
def note(midi):
    return 440 * 2 ** ((midi - 69) / 12)
def noise(t, lo, hi):
    v = sosfilt(butter(3, [lo, hi], btype="band", fs=RATE, output="sos"), rng.standard_normal(t.size))
    return v / v.std()
def ping(start, m, gain, pan=0):
    t = timeline(2.1)
    x = sum(np.sin(2*pi*note(m)*r*t) * a * np.exp(-t*d) for r,a,d in
            [(1,1,3.7), (2.006,.34,5.8), (3.997,.09,8), (5.43,.045,20)])
    x *= env(t, .004, .22)
    for i, level in enumerate((1,.26,.14,.07)):
        add(start + .375*i, x, gain*level, pan*(-1)**i)
def impact(start, gain, long=False):
    t = timeline(2.8 if long else .52)
    x = np.sin(2*pi*(43*t + 4*(1-np.exp(-23*t)))) * np.exp(-t*(2.8 if long else 10))
    x += noise(t,140,1700)*.15*np.exp(-t*(7 if long else 35))
    add(start, x*env(t,.002,.1),gain)
def sweep(end, length, gain):
    t = timeline(length)
    for p in (-.82,.82):
        x = noise(t,270,2300)*.64 + noise(t,3500,8500)*.17
        add(end-length, x*(t/length)**2 * env(t,.2,.07),gain,p)
def bow(start, m, gain, pan):
    t = timeline(10)
    f = note(m)
    phase = 2*pi*(f*(1+pan*.0016)*t) + .16*np.sin(t*2.9+pan)
    x = (np.sin(phase) + .32*np.sin(2*phase) + .15*np.sin(3*phase) + .08*np.sin(5*phase))
    add(start, x * env(t,2.45,3.15) * (.83+.17*np.cos(3*t+m)),gain,pan)
def pulse(start, m, gain, duration):
    t = timeline(duration)
    phase = 2*pi*note(m)*t
    x = np.sin(phase) + .42*np.sin(2*phase)*np.exp(-4*t) + .16*np.sin(3*phase)*np.exp(-8*t)
    add(start, x*env(t,.016,.18)*np.exp(-t*.91),gain)
def tick(start, gain, pan):
    t = timeline(.125)
    y = noise(t,2600,7800)*.65 + np.sin(2*pi*1240*t)
    add(start,y*env(t,.0006,.04)*np.exp(-51*t),gain,pan)

# D minor, pedal bass, a displaced fifth that returns on the final title.
chords = [(38,45,53,64),(34,41,50,57),(36,43,52,62),(31,38,53,57),
          (38,45,53,60),(34,41,53,62),(36,43,50,64),(33,40,52,58)]
for i, s in enumerate(range(0,164,8)):
    c = chords[i % len(chords)]
    for k, m in enumerate(c):
        for p in (-.66, .66):
            bow(s, m, [.036,.024,.017,.009][k]*(.65 if s<8 or 96<=s<120 else 1), p)
for bar in range(82):
    s = 2*bar
    root = chords[(s//8)%8][0]
    if s < 10:
        if s in (0,6):
            pulse(s,38,.108,2)
        continue
    density = 1 if s < 24 or 100 <= s < 116 else 3 if 60<=s<100 or s>=142 else 2
    for j, offset in enumerate([0,.75,1.5][:density]):
        pulse(s+offset,root + (12 if j==1 else 0),.117 if not j else .060,[.69,.61,.41][j])
    if density >= 2:
        impact(s,.176)
        impact(s+1.25 if bar%2 else s+1,.085)
    for j in range(8 if density==3 else 4):
        tick(s + j*(.25 if density==3 else .5), (.025 if j%3==0 else .011), .47*(-1)**j)
    if density==3 and s<162:
        for j, offset in enumerate([.25,.75,1.125,1.75]):
            if bar%2==0 or j==2:
                ping(s+offset,[62,69,65,64][(bar+j)%4],.018,(-1)**j*.61)
for s in (0,10,24,36,60,74,88,100,116,128,142,154,174):
    impact(s, .30 if s!=0 else .22, True)
    if s:
        sweep(s, 2 if s in (24,74,116,154) else 3.65,.035)
for s in (1,11,37,51,101,117,129,143,155):
    for i,m in enumerate((62,69,65)):
        ping(s+[0,1.5,2.25][i],m,.052,[.18,-.33,.11][i])
for s in (4,5,6,7,8,9,50,51,52,53,54,55,56,57,58,59,162,162.5,163,163.5):
    tick(s,.054,-.12)
sweep(164,4,.051)
# A hard vacuum for the number. 164.0 to 167.0 is intentionally silent.
out[:,round(163.87*RATE):164*RATE] *= np.linspace(1,0,round(.13*RATE))
out[:,164*RATE:] = 0
for i in range(7):
    tick(167+i,.046,(-1)**i*.24)
pulse(167,38,.118,5.5)
for p in (-.71,.71):
    bow(169,53,.026,p)
    bow(170,57,.028,p)
    bow(171,62,.023,p)
sweep(174,2,.022)
impact(174,.27,True)
pulse(174,38,.15,4)
for i,m in enumerate([62,69,74]):
    ping(174+i*.5,m,.080,[-.12,.27,0][i])
out[:,-RATE*2:] *= np.linspace(1,0,RATE*2)
out = np.tanh(out*1.85)
out *= .76 / np.max(np.abs(out))
def render():
    dest = Path(__file__).with_name('Thirty-Two.mp3')
    with av.open(str(dest), mode='w') as file:
        stream = file.add_stream('libmp3lame',rate=RATE)
        stream.layout='stereo'
        stream.bit_rate=192000
        for i in range(0, out.shape[1], 1152*16):
            frame=av.AudioFrame.from_ndarray(np.ascontiguousarray(out[:,i:i+1152*16]),format='fltp',layout='stereo')
            frame.sample_rate=RATE
            for packet in stream.encode(frame):
                file.mux(packet)
        for packet in stream.encode(None):
            file.mux(packet)
    with av.open(str(dest)) as file:
        frames = sum(f.samples for f in file.decode(audio=0))
    print(dest.name, frames/RATE, 'seconds')
    assert frames == RATE * 180
if __name__ == '__main__':
    render()

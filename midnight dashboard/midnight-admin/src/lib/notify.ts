const KEY = 'midnight:desktop-alerts';
let audio: AudioContext | null = null;

function stored(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function store(value: string) {
  try {
    localStorage.setItem(KEY, value);
  } catch {
  }
}

export type DesktopState = 'unsupported' | 'blocked' | 'off' | 'on';

export function desktopState(): DesktopState {
  if (!('Notification' in window)) return 'unsupported';
  if (Notification.permission === 'denied') return 'blocked';
  if (Notification.permission === 'granted' && stored() !== 'off') return 'on';
  return 'off';
}

export async function setDesktop(on: boolean): Promise<DesktopState> {
  if (!('Notification' in window)) return 'unsupported';
  if (!on) {
    store('off');
    return desktopState();
  }
  const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
  if (permission === 'granted') store('on');
  return desktopState();
}

function unlockAudio() {
  if (!audio) audio = new AudioContext();
  if (audio.state === 'suspended') void audio.resume();
}
window.addEventListener('pointerdown', unlockAudio, { once: true });
window.addEventListener('keydown', unlockAudio, { once: true });

export function chime() {
  try {
    if (!audio) audio = new AudioContext();
    const start = audio.currentTime;
    [880, 1320].forEach((freq, i) => {
      const osc = audio!.createOscillator();
      const gain = audio!.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, start + i * 0.16);
      gain.gain.exponentialRampToValueAtTime(0.18, start + i * 0.16 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + i * 0.16 + 0.28);
      osc.connect(gain).connect(audio!.destination);
      osc.start(start + i * 0.16);
      osc.stop(start + i * 0.16 + 0.3);
    });
  } catch {
  }
}

export function desktopAlert(title: string, body: string, tag: string, onClick: () => void) {
  if (desktopState() !== 'on') return;
  try {
    const n = new Notification(title, { body, tag, icon: '/logo.png', requireInteraction: true });
    n.onclick = () => {
      window.focus();
      onClick();
      n.close();
    };
  } catch {
  }
}

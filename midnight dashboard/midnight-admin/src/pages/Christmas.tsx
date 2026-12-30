import { CalendarCheck, Gift, Play, Sparkles, Trash2 } from 'lucide-react';
import { PageHeader } from '../components/ui/basics';
import { ChristmasPanel } from '../components/ChristmasPanel';

const STEPS = [
  { icon: Gift, title: 'Set it up', body: 'In "Christmas settings" at the bottom pick the event channel. A drop channel and a top 3 role are optional. Press Save.' },
  { icon: Sparkles, title: 'Turn on the look', body: 'Under "Christmas look of the bot" pick Auto. The bot gets festive cards and goes back to normal by itself after January 6.' },
  { icon: Play, title: 'Start the event', body: 'Choose how many days it runs and press Start Christmas. It ends on its own, pays out the prizes and posts the winners.' },
  { icon: Trash2, title: 'After Christmas', body: 'Nothing to do: when the winners\' ticket perk runs out, the bot removes the team roles and the event card. You can also clean up early with the buttons.' },
];

export default function Christmas() {
  return (
    <>
      <PageHeader title="Christmas" subtitle="Everything for Christmas in one place: the Elves vs Reindeer event, the festive look of the bot and the clean up afterwards." />
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {STEPS.map((s, i) => (
          <div key={s.title} className="relative overflow-hidden rounded-2xl border border-white/[0.07] bg-gradient-to-b from-white/[0.05] to-white/[0.015] p-4">
            <span aria-hidden="true" className="pointer-events-none absolute -right-8 -top-10 h-28 w-28 rounded-full opacity-20 blur-2xl" style={{ background: i % 2 ? '#E74C3C' : '#2ECC71' }} />
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-white/[0.07] text-xs font-bold text-white">{i + 1}</span>
              <s.icon className="h-4 w-4 text-[#C5CCDB]" />
              <p className="text-sm font-semibold text-white">{s.title}</p>
            </div>
            <p className="mt-2 text-[12px] leading-relaxed text-muted">{s.body}</p>
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-4">
        <ChristmasPanel />
        <p className="flex items-center gap-1.5 text-[11px] text-muted"><CalendarCheck className="h-3.5 w-3.5" />Members use /xmas join, /xmas me, /xmas advent and /xmas top. Admins also have /xmas start, end, give, team, frenzy and drop.</p>
      </div>
    </>
  );
}

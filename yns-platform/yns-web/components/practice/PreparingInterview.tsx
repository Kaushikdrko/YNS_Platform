import { Bot, Loader2, ShieldCheck, Sparkles } from 'lucide-react';

export function PreparingInterview({ isResuming }: { isResuming: boolean }) {
  if (isResuming) {
    return (
      <section role="status" className="flex items-center gap-3 rounded-[18px] border border-[#ead8cc] bg-white p-6 shadow-sm">
        <Loader2 className="h-5 w-5 animate-spin text-[#ad2d1f]" aria-hidden="true" />
        <p className="text-sm font-bold text-[#8a7c75]">Loading your interview...</p>
      </section>
    );
  }

  return (
    <section className="rounded-[18px] border border-[#ead8cc] bg-white p-6 shadow-sm sm:p-8">
      <div className="mx-auto flex max-w-3xl flex-col items-center text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-[18px] bg-[#fff1e9] text-[#ad2d1f]">
          <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
        </span>
        <h2 className="mt-5 text-2xl font-extrabold tracking-tight text-[#271f1b]">Building your personalized interview</h2>
        <p className="mt-3 max-w-xl text-sm font-semibold leading-6 text-[#8a7c75]">
          The AI is preparing fresh questions for this session. Your timer will start once the first generated question is ready.
        </p>

        <div className="mt-8 grid w-full gap-3 sm:grid-cols-3">
          {[
            { icon: Sparkles, title: 'Personalizing', description: 'Using your selected practice mode' },
            { icon: Bot, title: 'Planning', description: 'Sequencing interview questions' },
            { icon: ShieldCheck, title: 'Calibrating', description: 'Preparing the feedback rubric' },
          ].map((item) => (
            <div key={item.title} className="rounded-xl border border-[#e8ded4] bg-[#faf7f2] p-4 text-left">
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-white text-[#ad2d1f] shadow-sm">
                <item.icon className="h-4 w-4" aria-hidden="true" />
              </span>
              <h3 className="mt-4 text-sm font-extrabold text-[#271f1b]">{item.title}</h3>
              <p className="mt-1 text-xs font-semibold leading-5 text-[#8a7c75]">{item.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

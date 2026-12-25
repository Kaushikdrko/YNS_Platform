import './globals.css';

import { DemoLabel } from '@/components/shared/DemoLabel';

export const metadata = {
  title: 'NextSteps Interview Simulator',
  description: 'AI interview simulator onboarding flow',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <DemoLabel />
      </body>
    </html>
  );
}

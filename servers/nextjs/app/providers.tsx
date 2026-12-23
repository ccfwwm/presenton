'use client';

import { Provider } from 'react-redux';
import { store } from '../store/store';
import ChatGptAuthRedirectHandler from './ChatGptAuthRedirectHandler';
import MotionPreferences from '@/components/motion/MotionPreferences';
import { ThemeProvider } from 'next-themes';

export function Providers({ children }: { children: React.ReactNode }) {
  return <ThemeProvider attribute="class" defaultTheme="light" enableSystem storageKey="presenton-theme"><Provider store={store}>
      <MotionPreferences />
      <ChatGptAuthRedirectHandler />
      {children}
  </Provider></ThemeProvider>;
}

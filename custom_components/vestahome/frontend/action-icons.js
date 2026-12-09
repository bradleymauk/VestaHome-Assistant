// WPF references: Shared.Wpf.Presentation/Themes/Theme.Buttons.xaml
// SaveGeometry / HistoryGeometry, and Icons/AppGlyphs.cs About E946 / Settings
// E713. Font-backed glyphs use portable vector counterparts, never a Windows
// font dependency. Keep the reviewed shapes centralized and snapshot-tested.
export const ACTION_ICON_PATHS=Object.freeze({
  addDashboard:'M3 11 12 3 21 11 M5 10v11h14V10 M12 12v6 M9 15h6',
  manage:'M3,5 L21,5 21,21 3,21 Z M7,2 L7,8 M17,2 L17,8 M3,10 L21,10 M7,14 L10,17 16,12',
  cancelPublish:'M5,6 L19,6 19,20 5,20 Z M5,10 L19,10 M8,4 L8,7 M16,4 L16,7 M10,13 L14,17 M14,13 L10,17',
  save:'M2,2 L19,2 22,5 22,22 2,22 Z M7,2 L7,9 17,9 17,2 M7,22 L7,14 17,14 17,22',
  history:'M12,3 A9,9 0 1 1 5.5,5.8 M3,3 L3,9 9,9 M12,7 L12,12 16,15',
  about:'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18 M12 10v7 M12 7v.2',
  eye:'M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0z',
  eyeOff:'M3 3l18 18 M10.5 6.1A10 10 0 0 1 12 6c6.4 0 10 6 10 6a16 16 0 0 1-2.7 3.1 M6.2 7.8A16 16 0 0 0 2 12s3.6 6 10 6a11 11 0 0 0 4-.8 M9.9 9.9a3 3 0 0 0 4.2 4.2',
  settings:'M9.66,4.35 L10.61,2.10 L13.39,2.10 L14.34,4.35 L15.76,4.94 L18.02,4.01 L19.99,5.98 L19.06,8.24 L19.65,9.66 L21.90,10.61 L21.90,13.39 L19.65,14.34 L19.06,15.76 L19.99,18.02 L18.02,19.99 L15.76,19.06 L14.34,19.65 L13.39,21.90 L10.61,21.90 L9.66,19.65 L8.24,19.06 L5.98,19.99 L4.01,18.02 L4.94,15.76 L4.35,14.34 L2.10,13.39 L2.10,10.61 L4.35,9.66 L4.94,8.24 L4.01,5.98 L5.98,4.01 L8.24,4.94 Z M16,12 A4,4 0 1 1 8,12 A4,4 0 1 1 16,12',
});
export function actionIcon(name){return `<svg viewBox="0 0 24 24" data-action-icon="${name}" aria-hidden="true"><path d="${ACTION_ICON_PATHS[name]}"/></svg>`;}

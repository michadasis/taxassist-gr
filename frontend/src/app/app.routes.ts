import { Routes } from '@angular/router';

// loadComponent = lazy loading: each page's code is downloaded only when the user opens it
export const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./chat/chat').then((m) => m.Chat),
    title: 'TaxAssist GR',
  },
  {
    // A conversation: its id comes into the component as an input (withComponentInputBinding)
    path: 'c/:id',
    loadComponent: () => import('./chat/chat').then((m) => m.Chat),
    title: 'TaxAssist GR',
  },
  {
    path: 'documents',
    loadComponent: () => import('./documents/documents').then((m) => m.Documents),
    title: 'Έγγραφα · TaxAssist GR',
  },
  { path: '**', redirectTo: '' },
];

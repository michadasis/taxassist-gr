import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';

import { DocumentInfo } from '../models';
import { DocumentsService } from './documents.service';

@Component({
  selector: 'app-documents',
  imports: [DatePipe],
  templateUrl: './documents.html',
  styleUrl: './documents.css',
})
export class Documents implements OnInit {
  private readonly api = inject(DocumentsService);

  readonly documents = signal<DocumentInfo[]>([]);
  readonly uploading = signal(false);
  readonly readOnly = signal(false);
  readonly message = signal<{ text: string; ok: boolean } | null>(null);

  ngOnInit(): void {
    this.api.health().subscribe({ next: (h) => this.readOnly.set(h.read_only) });
    this.load();
  }

  load(): void {
    this.api.list().subscribe({
      next: (docs) => this.documents.set(docs),
      error: () => this.message.set({ text: 'Δεν φορτώθηκαν τα έγγραφα.', ok: false }),
    });
  }

  onFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    this.uploading.set(true);
    this.message.set(null);
    this.api.upload(file).subscribe({
      next: (doc) => {
        this.documents.update((list) => [...list, doc]);
        this.message.set({
          text: `Το «${doc.name}» προστέθηκε (${doc.chunks} κομμάτια).`,
          ok: true,
        });
      },
      error: (err: HttpErrorResponse) => {
        this.message.set({ text: err.error?.detail ?? 'Το ανέβασμα απέτυχε.', ok: false });
        this.uploading.set(false);
      },
      complete: () => {
        this.uploading.set(false);
        input.value = ''; // so the same file can be chosen again
      },
    });
  }

  remove(doc: DocumentInfo): void {
    this.api.remove(doc.id).subscribe({
      next: () => this.documents.update((list) => list.filter((d) => d.id !== doc.id)),
      error: () => this.message.set({ text: 'Η διαγραφή απέτυχε.', ok: false }),
    });
  }
}

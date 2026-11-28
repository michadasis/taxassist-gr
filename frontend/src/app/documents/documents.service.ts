import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { DocumentInfo } from '../models';

/** The knowledge base API. HttpClient returns Observables that send the request when subscribed. */
@Injectable({ providedIn: 'root' })
export class DocumentsService {
  private readonly http = inject(HttpClient);

  /** read_only = public demo: the server refuses uploads and deletes */
  health(): Observable<{ read_only: boolean }> {
    return this.http.get<{ read_only: boolean }>('/api/health');
  }

  list(): Observable<DocumentInfo[]> {
    return this.http.get<DocumentInfo[]>('/api/documents');
  }

  upload(file: File): Observable<DocumentInfo> {
    // multipart/form-data, the same encoding a plain HTML <form> uses for files
    const form = new FormData();
    form.append('file', file);
    return this.http.post<DocumentInfo>('/api/documents', form);
  }

  remove(id: number): Observable<void> {
    return this.http.delete<void>(`/api/documents/${id}`);
  }
}

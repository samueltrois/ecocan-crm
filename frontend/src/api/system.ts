// [T-03] Status der Fremdsystem-Adapter (GET /system/adapter, Block P, Scheibe C). Nie Zugangsdaten, nur Namen.
import { apiAnfrage } from './client';
import type { AdapterStatus } from './typen';

export function adapterStatusLaden(signal?: AbortSignal): Promise<AdapterStatus> {
  return apiAnfrage('/system/adapter', { signal });
}

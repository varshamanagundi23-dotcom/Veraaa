import type { WardrobeItem } from './storage';

export interface RecommendationCard {
  outfit_id: string;
  items: WardrobeItem[];
  total_score: number;
  reasoning?: string[];
  [key: string]: any;
}

export interface RecommendationResult {
  success: boolean;
  user_id: string;
  recommendations: RecommendationCard[];
  generated_at?: string;
}

const API_TIMEOUT_MS = 8000;
const API_RETRY_COUNT = 2;

async function fetchWithTimeout(
  url: string,
  options: RequestInit = {},
  timeoutMs: number = API_TIMEOUT_MS,
): Promise<Response> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    window.clearTimeout(timeout);
  }
}

async function fetchJsonWithRetry<T>(
  url: string,
  options: RequestInit = {},
  retries = API_RETRY_COUNT,
): Promise<T> {
  let lastError: unknown;

  for (let attempt = 0; attempt <= retries; attempt += 1) {
    try {
      const response = await fetchWithTimeout(url, options);
      if (!response.ok) {
        const body = await response.text();
        throw new Error(`Request failed ${response.status}: ${response.statusText} ${body}`);
      }

      return (await response.json()) as T;
    } catch (error) {
      lastError = error;
      if (attempt === retries) {
        throw error;
      }

      if (error instanceof DOMException && error.name === 'AbortError') {
        continue;
      }

      if (error instanceof Error && /network error|failed to fetch|timeout/i.test(error.message)) {
        continue;
      }

      throw error;
    }
  }

  throw lastError;
}

export async function fetchRecommendationOutfits(
  userEmail: string,
  count: number = 6,
  occasion?: string,
  weatherTemp?: number,
  weatherConditions?: string,
): Promise<RecommendationCard[]> {
  const params = new URLSearchParams();
  params.set('user_email', userEmail);
  params.set('num_recommendations', String(count));
  if (occasion) params.set('occasion', occasion);
  if (weatherTemp !== undefined) params.set('weather_temp', String(weatherTemp));
  if (weatherConditions) params.set('weather_conditions', weatherConditions);

  const url = `/api/v1/recommendations?${params.toString()}`;
  const json = await fetchJsonWithRetry<RecommendationResult>(url, {
    method: 'GET',
    headers: { 'Accept': 'application/json' },
  });

  if (!json.success || !Array.isArray(json.recommendations)) {
    throw new Error('Invalid recommendation response');
  }

  // Normalize recommendation items to the frontend WardrobeItem shape so
  // components can render reliably regardless of backend field names.
  const normalized = json.recommendations.map(rec => {
    const items = Array.isArray(rec.items)
      ? rec.items.map((it: any) => ({
          id: it.item_id ?? it.id ?? String(it._id ?? ''),
          type: it.category ?? it.type ?? 'unknown',
          image: it.image_path ?? it.image ?? '',
          color: it.primary_color ?? it.color ?? '',
          wornCount: Number(it.times_worn ?? it.wornCount ?? 0),
          // keep all original fields for deeper views
          ...it,
        }))
      : [];

    return {
      ...rec,
      items,
    };
  });

  return normalized;
}

export async function submitRecommendationFeedback(
  userEmail: string,
  outfitId: string,
  liked: boolean,
  worn: boolean,
  saved: boolean,
  notes?: string,
): Promise<void> {
  const params = new URLSearchParams();
  params.set('user_email', userEmail);
  params.set('liked', String(liked));
  params.set('worn', String(worn));
  params.set('saved', String(saved));
  if (notes) params.set('notes', notes);

  const response = await fetch(`/api/v1/recommendations/feedback/${encodeURIComponent(outfitId)}?${params.toString()}`, {
    method: 'POST',
  });

  if (!response.ok) {
    const body = await response.text();
    throw new Error(`Feedback API failed: ${response.statusText} ${body}`);
  }
}

export async function trackRecommendationInteraction(
  userEmail: string,
  outfitId: string,
  interactionType: string,
  metadata?: Record<string, any>,
): Promise<void> {
  const payload = {
    user_id: userEmail,
    outfit_id: outfitId,
    interaction_type: interactionType,
    metadata: metadata ?? {},
  };

  const response = await fetch('/api/v1/recommendations/learning/track-interaction', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`Interaction tracking failed: ${response.statusText}`);
  }
}

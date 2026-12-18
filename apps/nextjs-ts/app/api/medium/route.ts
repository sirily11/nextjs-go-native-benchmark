import { createHash } from 'node:crypto';
import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

interface OrderItem {
  id: string;
  category: string;
  price: number;
  quantity: number;
  rating: number;
  tags?: string[];
}

interface MediumRequest {
  seed?: number;
  items: OrderItem[];
}

interface CategoryStats {
  count: number;
  totalRevenue: number;
  avgRating: number;
  minPrice: number;
  maxPrice: number;
}

export async function POST(request: NextRequest) {
  let body: MediumRequest;
  try {
    body = (await request.json()) as MediumRequest;
  } catch {
    return NextResponse.json({ error: 'invalid json' }, { status: 400 });
  }

  if (!body || !Array.isArray(body.items) || body.items.length === 0) {
    return NextResponse.json({ error: 'items required' }, { status: 400 });
  }

  const validItems: Array<OrderItem & { revenue: number }> = [];
  const catAccum = new Map<
    string,
    { count: number; totalRevenue: number; sumRating: number; minPrice: number; maxPrice: number }
  >();

  for (const item of body.items) {
    if (item.price <= 0 || item.quantity <= 0) continue;
    const revenue = item.price * item.quantity;
    validItems.push({ ...item, revenue });

    const existing = catAccum.get(item.category);
    if (!existing) {
      catAccum.set(item.category, {
        count: 1,
        totalRevenue: revenue,
        sumRating: item.rating,
        minPrice: item.price,
        maxPrice: item.price,
      });
    } else {
      existing.count += 1;
      existing.totalRevenue += revenue;
      existing.sumRating += item.rating;
      if (item.price < existing.minPrice) existing.minPrice = item.price;
      if (item.price > existing.maxPrice) existing.maxPrice = item.price;
    }
  }

  validItems.sort((a, b) => b.revenue - a.revenue || a.id.localeCompare(b.id));

  const topItems = validItems.slice(0, 10).map((it) => ({
    id: it.id,
    category: it.category,
    revenue: Math.round(it.revenue * 100) / 100,
  }));

  const revenuesAsc = validItems.map((it) => it.revenue).reverse();
  const n = revenuesAsc.length;
  const p50Revenue = n > 0 ? Math.round(revenuesAsc[Math.floor((n - 1) * 0.5)] * 100) / 100 : 0;
  const p95Revenue = n > 0 ? Math.round(revenuesAsc[Math.floor((n - 1) * 0.95)] * 100) / 100 : 0;

  const sortedCategories = Array.from(catAccum.keys()).sort();
  const categories: Record<string, CategoryStats> = {};
  let canonical = `seed=${body.seed ?? 0};count=${n};`;
  for (const cat of sortedCategories) {
    const acc = catAccum.get(cat)!;
    const stats: CategoryStats = {
      count: acc.count,
      totalRevenue: Math.round(acc.totalRevenue * 100) / 100,
      avgRating: Math.round((acc.sumRating / acc.count) * 1000) / 1000,
      minPrice: acc.minPrice,
      maxPrice: acc.maxPrice,
    };
    categories[cat] = stats;
    canonical += `${cat}:${stats.count}:${stats.totalRevenue.toFixed(2)};`;
  }

  // Iterative SHA-256 signing chain (50 rounds)
  let digest = Buffer.from(canonical, 'utf8');
  for (let i = 0; i < 50; i++) {
    digest = createHash('sha256').update(digest).digest();
  }
  const checksum = digest.toString('hex');

  return NextResponse.json({
    runtime: 'ts',
    itemCount: n,
    categories,
    topItems,
    p50Revenue,
    p95Revenue,
    checksum,
  });
}

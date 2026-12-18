import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
  const name = request.nextUrl.searchParams.get('name') || 'benchmark';
  return NextResponse.json({
    status: 'ok',
    runtime: 'ts',
    message: `Hello, ${name}!`,
    timestamp: Date.now(),
  });
}

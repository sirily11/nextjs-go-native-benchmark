import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  output: 'standalone',
  experimental: {
    goRoutes: true,
  },
};

export default nextConfig;

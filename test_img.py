import urllib.request
req = urllib.request.Request('https://picsum.photos/seed/artisan-test/800/800', headers={'User-Agent': 'ArtisanTrace/1.0'})
resp = urllib.request.urlopen(req, timeout=15)
print(f'Status: {resp.status}')
print(f'Content-Type: {resp.headers.get("Content-Type")}')
print(f'Length: {len(resp.read())} bytes')
resp.close()

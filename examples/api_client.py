from lahjafair.client import LahjaFairClient
client = LahjaFairClient("http://127.0.0.1:8765")
print(client.health())
print(client.datasets())

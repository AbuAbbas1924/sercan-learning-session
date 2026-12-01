from redis import Redis

print(Redis(host="127.0.0.1", port=6379, db=0).ping())
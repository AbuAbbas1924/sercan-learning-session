from redis import Redis


r = Redis(host="127.0.0.1", port=6379, db=0)

r.set("login:test", "hello", ex=60)

print(r.get("login:test"))  # b'hello' by default
print(r.ttl("login:test"))  # Seconds remaining, about 60

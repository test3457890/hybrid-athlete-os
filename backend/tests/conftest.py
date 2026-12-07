def enable(client, headers, *purposes):
    choices = client.get("/api/privacy", headers=headers).json()
    for purpose in purposes:
        reply = client.put(f"/api/privacy/{purpose}", headers=headers, json={
            "enabled": True, "revision": choices[purpose]["revision"],
        })
        assert reply.status_code == 200, reply.text

from fastapi import HTTPException, Request


async def bounded_body(request: Request, *, maximum: int, detail: str) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > maximum - len(body):
            raise HTTPException(413, detail)
        body.extend(chunk)
    if not body:
        raise HTTPException(413, detail)
    return bytes(body)

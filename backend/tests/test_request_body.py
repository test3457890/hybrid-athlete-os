import asyncio

import pytest
from fastapi import HTTPException

from app.request_body import bounded_body


class Stream:
    async def stream(self):
        yield b"123"
        yield b"456"
        pytest.fail("The reader continued after reaching the size limit")


def test_bounded_body_stops_reading_when_limit_is_exceeded():
    with pytest.raises(HTTPException) as error:
        asyncio.run(bounded_body(Stream(), maximum=5, detail="Body too large"))
    assert error.value.status_code == 413

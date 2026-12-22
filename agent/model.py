"""Responses API transport. A local thread remembers its last response ID."""

import base64
import json
import time

from agent import tools

MODEL = "gpt-5.5"


def chat(client, media, previous, content, prompt, schema, effort):
    started = time.monotonic()
    trace = {"instructions": prompt, "model": MODEL, "reasoning": effort, "calls": []}
    inputs = [{"role": "user", "content": content}]
    for _ in range(8):
        response = client.responses.parse(
            model=MODEL,
            instructions=prompt,
            previous_response_id=previous,
            input=inputs,
            text_format=schema,
            text={"verbosity": "low"},
            reasoning={"effort": effort},
            tools=[*tools.declarations(), {"type": "web_search"}],
            store=True,
        )
        trace["calls"].append(
            {
                "usage": response.usage.model_dump() if response.usage else None,
                "steps": [
                    item.model_dump(mode="json")
                    for item in response.output
                    if item.type not in ("reasoning", "message")
                ],
            }
        )
        previous = response.id
        inputs = []
        for call in response.output:
            if call.type == "function_call":
                result = tools.execute(call, client, media)
                trace["calls"][-1]["steps"].append({"result": result})
                output = json.dumps(result, ensure_ascii=False)
                if result.get("images"):
                    parts = [{"type": "input_text", "text": output}]
                    for name in result["images"]:
                        data = base64.b64encode(media.path(name).read_bytes()).decode()
                        parts.append(
                            {"type": "input_image", "image_url": f"data:image/png;base64,{data}"}
                        )
                    output = parts
                inputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": output,
                    }
                )
        if not inputs:
            reply = response.output_parsed
            if reply is None:
                raise ValueError("No structured reply. Try a different classroom request.")
            trace.update(reply=reply.model_dump(), seconds=round(time.monotonic() - started, 2))
            return previous, reply, trace
    raise ValueError("Stopped after eight model rounds.")

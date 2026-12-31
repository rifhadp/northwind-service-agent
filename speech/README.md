# Call analytics — Azure AI Speech + call-driver classification

A small extension to the Northwind Service Agent: a recorded customer **call** is
transcribed with **Azure AI Speech**, classified by **call driver**
(return / exchange / complaint / inquiry) with sentiment and a one-line summary,
and surfaced in a **dashboard**. This is the speech-analytics / call-driver-
classification pattern a contact-center or agent-assist stack runs over real calls.

Fictional retailer, synthetic calls. Not a production system.

## Pipeline

```
call.wav ──► Azure AI Speech (STT) ──► transcript ──► model (GPT-4o / Claude)
                                                         │
                                            {driver, confidence, sentiment, summary}
                                                         │
                                                   data/calls.json ──► Streamlit dashboard
```

## Run it

```bash
# add to .env:  AZURE_SPEECH_KEY, AZURE_SPEECH_REGION  (+ a model key)
pip install azure-cognitiveservices-speech
python -m speech.pipeline          # transcribe + classify the sample calls -> data/calls.json
make run                           # open the "Call analytics" page in the Streamlit app
```

The dashboard reads `data/calls.json`, which is committed with sample output, so
it renders **without any keys**. Running the pipeline regenerates it from the
audio in `speech/samples/` using Azure AI Speech and the model gateway.

## Files

| File | Role |
|---|---|
| `speech/transcribe.py` | Azure AI Speech continuous recognition (lazy SDK import) |
| `speech/classify.py` | Call-driver classification via the OpenAI/Anthropic model gateway |
| `speech/pipeline.py` | audio → transcript → driver → `data/calls.json` |
| `speech/samples/*.wav` | Four synthetic 16 kHz calls (return, exchange, complaint, inquiry) |
| `app/pages/2_Call_analytics.py` | Dashboard: driver mix, sentiment, transcripts, audio |
| `data/calls.json` | Sample pipeline output (committed so the dashboard runs offline) |

## Why it's here

Extends the agent from text to **voice**: the same grounding-and-routing thinking
applied to call transcripts. Call-driver classification is what lets a support org
see *why* customers call and route or staff against it.

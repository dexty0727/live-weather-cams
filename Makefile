.PHONY: install dev demo live test collect report docker

install:
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

demo:            ## run with sample data (no keys)
	DEMO_MODE=true VISION_ENABLED=true .venv/bin/uvicorn app.main:app --reload --port 8000

live:            ## run with real data (reads .env)
	DEMO_MODE=false .venv/bin/uvicorn app.main:app --reload --port 8000

test:
	.venv/bin/pytest -q

collect:         ## one collection pass over data/watchlist.csv
	.venv/bin/python -m app.collector

report:          ## print analytics from the observation log
	.venv/bin/python -m app.analytics

docker:
	docker build -t live-weather-cams . && docker run --rm -p 8000:8000 --env-file .env live-weather-cams

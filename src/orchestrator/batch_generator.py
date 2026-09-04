import sys
import json
import argparse
import math

def main():
    parser = argparse.ArgumentParser(description="Batch companies for workers")
    parser.add_argument('--tickers', required=True, nargs='+', help="List of tickers")
    parser.add_argument('--max-workers', type=int, default=10, help="Max number of workers")
    args = parser.parse_args()

    tickers = args.tickers
    num_tickers = len(tickers)
    
    # We want approx 5 companies per worker, up to max_workers
    # If 42 companies, 42/5 = 8.4 -> 9 workers. 
    # If 10 companies, 10/5 = 2 workers.
    
    num_workers = min(args.max_workers, math.ceil(num_tickers / 5.0))
    if num_workers == 0:
        num_workers = 1
        
    batch_size = math.ceil(num_tickers / num_workers)
    
    batches = []
    for i in range(0, num_tickers, batch_size):
        batches.append(tickers[i:i + batch_size])
        
    print(json.dumps({"num_batches": len(batches), "batches": batches}))

if __name__ == "__main__":
    main()

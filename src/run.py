from Collector import Collector

try:
    collector = Collector()
    collector.run()
except Exception as e:
    print(f"Error running collector: {e}")
    
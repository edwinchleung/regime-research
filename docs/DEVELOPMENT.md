# Development Guide

## Contributing

This guide covers development setup, coding standards, testing, and contribution workflows for the HMM Regime Trading System.

## Development Environment

### Prerequisites

- **Python**: 3.12+
- **Node.js**: 18+
- **uv**: Latest version
- **Git**: For version control

### Setup

```bash
# Clone repository
git clone https://github.com/kklmfao/regime.git
cd regime

# Python environment
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e ".[dev]"

# Frontend dependencies
cd dashboard
npm install
cd ..

# Pre-commit hooks (optional but recommended)
pre-commit install
```

## Project Structure

### Package Organization

```
src/regime/
├── config.py              # Central configuration
├── core/                  # HMM and walk-forward logic
├── portfolio/            # Portfolio construction
├── trading/              # Live/paper trading
├── simulation/           # Real-time simulation
├── api/                  # FastAPI backend
├── viz/                  # Visualization utilities
├── utils/                # Shared utilities
└── cli/                  # Command-line interfaces
```

### Key Design Principles

1. **Modular Architecture**: Each subpackage has clear responsibilities
2. **Configuration-Driven**: Minimal hardcoded parameters
3. **Type Safety**: Comprehensive type hints throughout
4. **Error Handling**: Graceful degradation and informative errors
5. **Testability**: Design for easy unit and integration testing

## Coding Standards

### Python Code Style

**Formatting**: Use `black` with default settings
```bash
black src/
```

**Import Organization**: Use `isort`
```bash
isort src/
```

**Type Checking**: Use `mypy`
```bash
mypy src/regime/
```

**Linting**: Use `ruff`
```bash
ruff check src/
```

### Code Conventions

**Naming**:
- Classes: `PascalCase` (e.g., `HMMRegimeClassifier`)
- Functions/variables: `snake_case` (e.g., `compute_features`)
- Constants: `UPPER_CASE` (e.g., `DEFAULT_VOL_TARGET`)
- Private methods: `_leading_underscore`

**Documentation**:
```python
def compute_regime_features(
    prices: pd.DataFrame,
    window: int = 63,
    vol_target: float = 0.10
) -> pd.DataFrame:
    """
    Compute technical features for regime classification.

    Args:
        prices: OHLCV price data with DatetimeIndex
        window: Rolling window for feature computation
        vol_target: Volatility targeting parameter

    Returns:
        DataFrame with engineered features

    Raises:
        ValueError: If prices DataFrame is empty or malformed
    """
```

**Error Handling**:
```python
try:
    result = risky_operation()
except SpecificException as e:
    logger.warning(f"Expected issue occurred: {e}")
    return default_value
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    raise
```

### TypeScript/React Standards

**Component Structure**:
```typescript
interface ComponentProps {
  data: PortfolioData;
  onUpdate?: (data: PortfolioData) => void;
}

export const ComponentName: React.FC<ComponentProps> = ({
  data,
  onUpdate
}) => {
  // Component implementation
};
```

**Hooks Pattern**:
```typescript
export const useDataFetcher = (url: string) => {
  const [data, setData] = useState<Data | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Implementation

  return { data, loading, error };
};
```

## Testing

### Test Structure

```
tests/
├── unit/                 # Unit tests for individual components
├── integration/          # Integration tests across modules
├── fixtures/             # Test data and mock objects
└── conftest.py          # Pytest configuration
```

### Testing Commands

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src/regime --cov-report=html

# Run specific test module
pytest tests/unit/test_classifier.py

# Run tests with verbose output
pytest -v

# Run performance/slow tests
pytest -m slow
```

### Test Categories

**Unit Tests**: Test individual functions and classes in isolation
```python
def test_feature_engineering():
    """Test feature computation with known inputs."""
    prices = create_test_prices()
    features = compute_features(prices)

    assert len(features) == len(prices)
    assert 'returns' in features.columns
    assert not features.isnull().any().any()
```

**Integration Tests**: Test component interactions
```python
async def test_simulation_pipeline():
    """Test complete simulation workflow."""
    config = SimulationConfig(mode='historical')
    engine = SimulationEngine(config)

    await engine.start()
    await asyncio.sleep(1)  # Let it run briefly
    await engine.stop()

    assert engine.portfolio.equity > 0
```

**Performance Tests**: Validate system performance
```python
@pytest.mark.slow
def test_large_portfolio_performance():
    """Ensure system handles 100+ assets efficiently."""
    tickers = [f'STOCK{i}' for i in range(100)]

    start_time = time.time()
    result = run_pipeline(tickers)
    duration = time.time() - start_time

    assert duration < 300  # Should complete within 5 minutes
```

### Mock Data and Fixtures

```python
@pytest.fixture
def sample_prices():
    """Generate realistic OHLCV data for testing."""
    dates = pd.date_range('2020-01-01', '2023-12-31', freq='D')
    np.random.seed(42)

    prices = pd.DataFrame({
        'open': 100 * np.cumprod(1 + np.random.normal(0, 0.02, len(dates))),
        'high': lambda x: x['open'] * (1 + np.random.uniform(0, 0.03, len(dates))),
        'low': lambda x: x['open'] * (1 - np.random.uniform(0, 0.03, len(dates))),
        'close': lambda x: x['open'] * (1 + np.random.normal(0, 0.02, len(dates))),
        'volume': np.random.randint(1000000, 10000000, len(dates))
    }, index=dates)

    return prices
```

## Adding New Features

### 1. Feature Planning

Before implementing:
- Define clear requirements and success criteria
- Consider impact on existing functionality
- Plan configuration changes if needed
- Design with testability in mind

### 2. Implementation Workflow

```bash
# Create feature branch
git checkout -b feature/new-feature-name

# Implement changes with tests
# ... development work ...

# Run test suite
pytest

# Run type checking
mypy src/

# Run linting
ruff check src/
black src/
isort src/

# Commit changes
git add .
git commit -m "Add new feature with tests"

# Push for review
git push origin feature/new-feature-name
```

### 3. Adding New CLI Commands

1. **Create command module** in `src/regime/cli/`
2. **Add entry point** to `pyproject.toml`
3. **Write tests** for command functionality
4. **Update documentation**

Example:
```python
# src/regime/cli/new_command.py
import click
from regime.config import load_config

@click.command()
@click.option('--config', default='multi', help='Configuration preset')
def new_command(config: str):
    """New command description."""
    config = load_config(config)
    # Implementation
    click.echo("Command executed successfully")

if __name__ == '__main__':
    new_command()
```

```toml
# pyproject.toml
[project.scripts]
regime-new-command = "regime.cli.new_command:new_command"
```

### 4. Adding New API Endpoints

1. **Create router** in `src/regime/api/routers/`
2. **Add schemas** to `src/regime/api/schemas.py`
3. **Register router** in `src/regime/api/main.py`
4. **Add frontend integration** if needed

Example:
```python
# src/regime/api/routers/new_endpoint.py
from fastapi import APIRouter
from regime.api.schemas import NewRequest, NewResponse

router = APIRouter(prefix="/api/new", tags=["new"])

@router.post("/endpoint", response_model=NewResponse)
async def new_endpoint(request: NewRequest):
    """New endpoint implementation."""
    # Process request
    return NewResponse(result="success")
```

## Performance Optimization

### Profiling

```bash
# Profile CLI commands
python -m cProfile -o profile_output.prof -m regime.cli.pipeline
python -c "import pstats; pstats.Stats('profile_output.prof').sort_stats('cumulative').print_stats(20)"

# Memory profiling
python -m memory_profiler regime.cli.pipeline

# Line-by-line profiling
kernprof -l -v script.py
```

### Optimization Guidelines

1. **Vectorize Operations**: Use numpy/pandas for numerical computations
2. **Cache Results**: Cache expensive computations when possible
3. **Lazy Loading**: Load data only when needed
4. **Batch Processing**: Process multiple items together
5. **Async Operations**: Use async/await for I/O operations

### Common Performance Issues

**Inefficient Loops**:
```python
# Slow
result = []
for i in range(len(df)):
    result.append(compute_something(df.iloc[i]))

# Fast
result = df.apply(compute_something, axis=1)
```

**Memory Leaks**:
```python
# Monitor memory usage in long-running processes
import psutil
import os

def log_memory_usage():
    process = psutil.Process(os.getpid())
    logger.info(f"Memory usage: {process.memory_info().rss / 1024 / 1024:.1f} MB")
```

## Debugging

### Logging Configuration

```python
import logging
from regime.utils.logging import setup_logging

# Configure logging
logger = setup_logging(level=logging.DEBUG)

# Use structured logging
logger.info("Processing portfolio", extra={
    'portfolio_size': len(positions),
    'timestamp': datetime.now().isoformat()
})
```

### Debugging Tools

**Interactive Debugging**:
```python
import pdb; pdb.set_trace()  # Traditional debugger
import ipdb; ipdb.set_trace()  # IPython debugger

# VS Code debugging
import debugpy
debugpy.breakpoint()
```

**Async Debugging**:
```python
import asyncio

async def debug_async_function():
    # Set breakpoint in async code
    import pdb; pdb.set_trace()
    result = await some_async_operation()
    return result
```

## Documentation

### Docstring Standards

Use Google-style docstrings:

```python
def compute_portfolio_metrics(
    returns: pd.Series,
    benchmark: Optional[pd.Series] = None
) -> Dict[str, float]:
    """
    Compute comprehensive portfolio performance metrics.

    Calculates standard risk-adjusted performance measures including
    Sharpe ratio, Sortino ratio, maximum drawdown, and Calmar ratio.

    Args:
        returns: Daily portfolio returns as a pandas Series
        benchmark: Optional benchmark returns for comparison

    Returns:
        Dictionary containing computed metrics:
            - sharpe: Sharpe ratio
            - sortino: Sortino ratio
            - max_drawdown: Maximum drawdown
            - calmar: Calmar ratio

    Raises:
        ValueError: If returns series is empty or contains NaN values

    Example:
        >>> returns = pd.Series([0.01, -0.02, 0.015])
        >>> metrics = compute_portfolio_metrics(returns)
        >>> print(f"Sharpe: {metrics['sharpe']:.2f}")
        Sharpe: 1.23
    """
```

### README Updates

When adding significant features:
1. Update main README.md
2. Add relevant documentation to docs/
3. Update CLI_REFERENCE.md if new commands added
4. Add examples to GETTING_STARTED.md

## Release Process

### Versioning

Use semantic versioning (MAJOR.MINOR.PATCH):
- **MAJOR**: Breaking changes
- **MINOR**: New features, backward compatible
- **PATCH**: Bug fixes

### Release Workflow

1. **Update Version**: Increment version in `pyproject.toml`
2. **Update Changelog**: Document changes in CHANGELOG.md
3. **Run Full Test Suite**: Ensure all tests pass
4. **Create Release Tag**: `git tag v1.2.3`
5. **Build Package**: `python -m build`
6. **Deploy**: Push to repository

## Troubleshooting Development Issues

### Common Setup Issues

**Import Errors**:
```bash
# Reinstall in development mode
uv pip install -e ".[dev]"

# Check PYTHONPATH
echo $PYTHONPATH
```

**Type Checking Issues**:
```bash
# Install type stubs
uv pip install types-requests types-PyYAML

# Check mypy configuration
cat mypy.ini
```

**Test Failures**:
```bash
# Run tests with more verbose output
pytest -v --tb=long

# Run specific failing test
pytest tests/unit/test_specific.py::test_function -v
```

### Performance Issues

**Slow Tests**:
```bash
# Profile test execution
pytest --durations=10

# Run only fast tests
pytest -m "not slow"
```

**Memory Issues**:
```bash
# Monitor memory usage during tests
pytest --memray

# Check for memory leaks
valgrind python -m pytest
```

## Getting Help

### Internal Resources

- **Code Documentation**: Comprehensive docstrings throughout codebase
- **Test Examples**: Look at test files for usage examples
- **Configuration Examples**: See config files in `src/regime/config/`

### External Resources

- **Python Development**: [Python Developer's Guide](https://devguide.python.org/)
- **FastAPI**: [FastAPI Documentation](https://fastapi.tiangolo.com/)
- **React/TypeScript**: [React TypeScript Cheatsheet](https://react-typescript-cheatsheet.netlify.app/)
- **Testing**: [pytest Documentation](https://docs.pytest.org/)

### Contributing Guidelines

1. **Follow Code Standards**: Use provided linting and formatting tools
2. **Write Tests**: Include tests for all new functionality
3. **Document Changes**: Update relevant documentation
4. **Small PRs**: Keep pull requests focused and manageable
5. **Clear Commit Messages**: Use descriptive commit messages
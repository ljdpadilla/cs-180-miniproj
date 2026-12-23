# Flood Damage Minimization Using SFINCS Surrogate Models and Constraint Optimization
 
**CS 180: Artificial Intelligence**

**Group members:** Emilio Tagudin, Lance Padilla

**Section:** THW

## Input files
 
| File | Description |
|---|---|
| `data/dem.tif` | Elevation map (GeoTIFF) covering all Metro Manila LGUs, in meters. |
| `data/metro_manila_lgus.geojson` | LGU boundary polygons. Each needs a `name` field that exactly matches the `city` names in the rainfall file. Spell Las Pinas and Paranaque the same way in both files. |
| `data/metro_manila_rainfall_scenarios.csv` | Hourly rainfall with columns `scenario_id`, `city`, `datetime` (UTC) and `rain_mm`. |

## Instructions to run
 
1. Install **Python 3.14**.
2. Install **Docker Desktop** and start it. SFINCS runs inside Docker and it is not a Python library.
3. Download the SFINCS engine image once:
 
   ```bash
   docker pull deltares/sfincs-cpu
   ```
 
4. Create and activate a virtual environment then install the libraries below:
 
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install hydromt-sfincs geopandas pandas numpy xarray
   ```
 
5. Put the three input files in the `data` folder.
6. Run the program from the project folder:
 
   ```bash
   python run_simulation.py
   ```
 
The script checks that Docker is running then simulates every scenario for every city. Each simulation uses the wettest 24-hour window of that scenario's rainfall.
 
## Output files (created in `runs/`)
 
| File | Contents |
|---|---|
| `hourly_results.csv` | One row per hour per simulation: `simulation_id`, `scenario_id`, `city`, `datetime`, `hour`, `flooded_area_km2`, `max_depth_m`, `rain_mm`. This is the dataset for the surrogate model. |
| `simulation_summary.csv` | One row per simulation: start, end, total and maximum hourly rainfall, maximum flooded area and maximum depth. |
| `simulation_failures.csv` | Simulations that failed, with the error message. |
| `scenario_order.csv` | The order in which scenarios were run. |
| `<scenario>_<city>/` | The SFINCS model files and results for each simulation. |
 
## Libraries to install on a clean Python 3.14 installation
 
| Library | Install name | Used for |
|---|---|---|
| HydroMT-SFINCS | `hydromt-sfincs` | Building the SFINCS models |
| GeoPandas | `geopandas` | Reading the LGU boundaries |
| pandas | `pandas` | Handling rainfall and result tables |
| NumPy | `numpy` | Numerical operations |
| xarray | `xarray` | Reading the SFINCS output |
| netCDF4 | `netcdf4` | Opening the `sfincs_map.nc` result files |
 

 
**External programs (not Python libraries):** Docker Desktop and the `deltares/sfincs-cpu` image.
 

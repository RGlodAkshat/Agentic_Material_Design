I'm planning to build an agentic workflow for autonomous material discovery and optimization, and I'd like your help in planning the overall approach.

### Current Hardware

* **Robotic Arm:** Elephant Robotics MyCobot 280 (Jetson Nano, 6-DOF Collaborative Robot)
* **3D Printer:** Bambu Lab H2S AMS Combo

### Initial Research Plan

My professor has suggested that we first build a **simulation pipeline** before introducing AI.

The workflow would be:

1. Create material and structural simulations (likely using **FEM**) in suitable simulation software. 
2. Predict the mechanical properties of different designs and materials.
3. Manufacture the most promising candidates using the 3D printer.
4. Experimentally validate the simulation results in the lab.
5. Compare the simulated and real-world performance, then iterate.

We'll be varying different printing parameters, material choices, and internal structures to study how they affect the final mechanical properties.

### Primary Goals

The main focus is on **bone-inspired (biomimetic) structures**. The ideal material/structure should:

* Be as lightweight as possible.
* Have very high strength, especially in the **Y direction**.
* Exhibit excellent impact resistance (for applications involving repeated impacts, such as jumping).
* Perform well in standard **stress-strain** testing as well as **impact testing**, with impact resistance being the highest priority.

### Long-Term Vision

Eventually, we'd like to automate this entire process using AI. The idea is for an AI agent to intelligently propose new structures, simulate them, analyze the results, select promising candidates, manufacture them, perform testing, and continuously improve future designs based on the collected data.

However, before introducing AI, we first want to build and validate the complete simulation and experimentation pipeline manually.

### What I Need Help With

Right now, my focus is on setting up the simulation workflow correctly.

I'd like guidance on:

* Which simulation software would be most suitable.
* How to model these bone-like lattice structures.
* Whether XFEM is the right approach or if other FEM techniques would be better.
* How to perform stress-strain and impact simulations accurately.
* How to organize the entire workflow so that it can later be automated by AI with minimal changes.

I'd appreciate a roadmap for building this simulation pipeline from scratch before moving on to the AI automation phase.

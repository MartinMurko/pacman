**SAMOTNI GUSAR** (LONELY PIRATE) - by Martin Murko

Agent for the EUTOPIA Pacman Capture the Flag contest.

**Team consists of:**
- **Plunderer**(attacker): collects food on the enemy side.
- **Warden**(defender): guards our food. Can also attack when that is better.

**Shared features:**
- Bayes filter that tracks where hidden enemies probably are. Both agents update the same estimate.
- Map analysis at the start: border squares and dead ends
- BFS pathfinding that avoids dangerous squares.

**Attacker**
- Avoids visible ghosts and dead ends in which a ghost could trap it.
- Treats an enemy that hops back and forth over the border as a ghost, so it does not get stuck at the border.
- Carry limit depends on how far home is, goes home early when a ghost is close or time is running out.
- Uses capsules to escape and eats far away food while the enemies are scared, does not waste a second capsule while they are still scared.
- When the border is guarded, moves along it to the entry furthest from the ghost.
- When nothing changes for a while and we are not ahead, it plans a safe trip for one food.

**Defender**
- Guards the border square closest to the food that is left.
- Chases visible invaders and hidden ones at their most likely square.
- Containment: at the start it solves results for every pair of squares on our half, and then only plays moves after which the invader can never get home, essentially pinning it in our territory, after which it needs to kill itself.
- Attacks when it is scared and when we are behind when the game is close to done.

**Constants**

- Tunable constants are at the top of classes. They were tuned in practice games against last year's teams and are probably close to optimal
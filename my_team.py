import random
import contest.util as util
from contest.capture_agents import CaptureAgent
from contest.game import Directions, Actions
from contest.util import nearest_point

def create_team(first_index, second_index, is_red, first='OffensiveReflexAgent', second='DefensiveReflexAgent', num_training=0):
    # Ustvari ekipo: en napadalec in en branilec.
    return [eval(first)(first_index), eval(second)(second_index)]

class ReflexCaptureAgent(CaptureAgent):
    #skupni razred za oba robota s pomožnimi funkcijami
    beliefs={}
    prev_food={}

    def register_initial_state(self,game_state):
        CaptureAgent.register_initial_state(self, game_state)
        self.start = game_state.get_agent_position(self.index)
        self.walls = game_state.get_walls()
        mid=self.walls.width//2
        #meje obeh strani
        if self.red:
            hx=mid-1
            ex=mid
        else:
            hx=mid
            ex=mid-1
        #vsa prosta polja na nasprotnikovi polovici
        self.enemy_side=[]
        for i in range (self.walls.width):
            for j in range (self.walls.height):
                if(not self.walls[i][j] and not self.is_home((i,j))):
                    self.enemy_side.append((i,j))
        self.enemy_set=set(self.enemy_side)
        #polja na meji, kjer lahko prestopimo na drugo stran
        self.home_border=[]
        for i in range (self.walls.height):
            if(not self.walls[hx][i] and not self.walls[ex][i]):
                self.home_border.append((hx,i))
        self.find_dead_ends()
        #izračun prostih polj  (za bayesov filter)
        self.all_cells=[]
        for i in range (self.walls.width):
            for j in range (self.walls.height):
                if(not self.walls[i][j]):
                    self.all_cells.append((i,j))
        self.init_beliefs(game_state)
        self.frozen_food=0
        self.frozen_score=0
        self.frozen_time=0
        self.in_deadlock=False

    def frozen_turns(self,game_state):
        #koliko naših potez je preteklo v zamrznjenem stanju igre (hrana in rezultat se ne spreminjata)
        frozen_food=len(self.get_food(game_state).as_list())+len(self.get_food_you_are_defending(game_state).as_list())
        frozen_score=self.get_score(game_state)
        if(self.frozen_food!=frozen_food or self.frozen_score!=frozen_score):
            self.frozen_food=frozen_food
            self.frozen_score=frozen_score
            self.frozen_time=0
        else:
            self.frozen_time+=1
        return self.frozen_time
            

    def init_beliefs(self,game_state):
        #bayes začetek: vsak nasprotnik je na svojem začetnem polju
        for o in self.get_opponents(game_state):
            ReflexCaptureAgent.beliefs[o]={game_state.get_initial_agent_position(o):1.0}
        ReflexCaptureAgent.prev_food[self.red]=set(self.get_food_you_are_defending(game_state).as_list())

    def elapse(self,o):
        #bayes korak 1: nasprotnik se je premaknil, verjetnost vsakega polja razdelimo med sosede
        old=ReflexCaptureAgent.beliefs[o]
        new={}
        for c in old:
            moves=self.neighbors(c)+[c]
            for n in moves:
                if(n not in new):
                    new[n]=0
                new[n]+=old[c]/len(moves)
        ReflexCaptureAgent.beliefs[o]=new

    def possible(self,c,st,team):
        #bayes korak 2: pacman je na naši strani, duh na njihovi in ne more biti 5 ali manj stran od nas, ker bi ga potem videli
        if(st.is_pacman!=self.is_home(c)):
            return False
        for t in team:
            if(util.manhattan_distance(c,t)<=5):
                return False
        return True

    def update_beliefs(self,game_state):
        #kliče se na začetku vsake naše poteze, spremeni porazdelitev
        mover=(self.index-1)%4   #nasprotnik, ki je bil na potezi tik pred nami
        if(mover in ReflexCaptureAgent.beliefs):
            self.elapse(mover)
        #če je hrana pojedena, potem zagotovo vemo njegovo pozicijo
        food=set(self.get_food_you_are_defending(game_state).as_list())
        for f in ReflexCaptureAgent.prev_food[self.red]:
            if(f not in food):
                ReflexCaptureAgent.beliefs[mover]={f:1.0}
        ReflexCaptureAgent.prev_food[self.red]=food
        mypos=self.my_pos(game_state)
        team=[]
        for i in self.get_team(game_state):
            team.append(game_state.get_agent_position(i))
        noisy=game_state.get_agent_distances()
        for o in self.get_opponents(game_state):
            st=game_state.get_agent_state(o)
            #če ga vidimo, vemo kje je
            if(st.get_position() is not None):
                p=st.get_position()
                ReflexCaptureAgent.beliefs[o]={(int(p[0]),int(p[1])):1.0}
                continue
            #bayes koraka 2 in 3: obdržimo samo polja, ki so možna in se ujemajo z noisy distancom
            old=ReflexCaptureAgent.beliefs[o]
            new={}
            t=0
            for c in old:
                if(not self.possible(c,st,team)):
                    continue
                p=old[c]*game_state.get_distance_prob(util.manhattan_distance(c,mypos),noisy[o])
                if(p>0):
                    new[c]=p
                    t+=p
            if(t==0):
                for c in self.all_cells:
                    if(self.possible(c,st,team) and game_state.get_distance_prob(util.manhattan_distance(c,mypos),noisy[o])>0):
                        new[c]=1
                        t+=1
            if(t==0):
                new={game_state.get_initial_agent_position(o):1}
                t=1
            for c in new:
                new[c]=new[c]/t
            ReflexCaptureAgent.beliefs[o]=new

    def estimate(self,o):
        #izračunamo najbolj verjetno polje nasprotnika
        b=ReflexCaptureAgent.beliefs[o]
        best=None
        bestp=-1
        for c in b:
            if(b[c]>bestp):
                best=c
                bestp=b[c]
        return best

    def find_dead_ends(self):
        #poišče slepe poti v labirintu
        cells=[]
        for i in range (self.walls.width):
            for j in range (self.walls.height):
                if(not self.walls[i][j]):
                    cells.append((i,j))
        #stopnja polja je enaka številu prostih sosedov, ki jih ima, začnemo iskati s polji, ki imajo stopnjo 1 saj so to konci mrtvih poti
        degree={}
        stack=[]
        for c in cells:
            degree[c]=len(self.neighbors(c))
            if(degree[c]<=1):
                stack.append(c)
        #odstranimo polje, če sosed postane slepi konec, ga dodamo na sklad
        removed=set()
        while(len(stack)>0):
            c=stack.pop()
            if(c in removed):
                continue
            removed.add(c)
            for n in self.neighbors(c):
                if(n not in removed):
                    degree[n]-=1
                    if(degree[n]<=1):
                        stack.append(n)
        #BFS iz jedra navzven v odstranjena polja in ugotovimo kako globoko v slepi poti je polje
        self.depth={}
        self.exit={}
        queue=[]
        for c in cells:
            if(c not in removed):
                self.depth[c]=0
                self.exit[c]=c
                queue.append(c)
        k=0
        while(k<len(queue)):
            c=queue[k]
            k+=1
            for n in self.neighbors(c):
                if(n in removed and n not in self.depth):
                    self.depth[n]=self.depth[c]+1
                    self.exit[n]=self.exit[c]
                    queue.append(n)
        self.dead_ends=[]
        for c in self.depth:
            if(self.depth[c]>0 and c in self.enemy_set):
                self.dead_ends.append(c)

    def choose_action(self,game_state):
        #izberemo eno veljavno potezo
        legal = game_state.get_legal_actions(self.index)
        try:
            self.update_beliefs(game_state)
            action=self.decide(game_state)
        except Exception:
            action=None
        if(action not in legal):
            action=random.choice(legal)
        return action

    def decide(self,game_state):
        #abstraktna funkcija za odločanje, mora biti implementirana
        raise NotImplementedError

    def my_pos(self,game_state):
        return game_state.get_agent_position(self.index)

    def dist(self,a,b):
        #razdalja med dvema poljema
        return self.get_maze_distance(a,b)

    def closest(self,pos,targets):
        #Najbližji cilj, glede na razdaljo
        best=None
        bestd=None
        for t in targets:
            d=self.dist(pos,t)
            if(bestd is None or d<bestd):
                best=t
                bestd=d
        return best

    def hdist(self,pos):
        #pot do najbližjega domačega polja
        return self.dist(pos,self.closest(pos,self.home_border))

    def visible_enemies(self,game_state):
        #vidni nasprotniki
        ene=[]
        for i in self.get_opponents(game_state):
            st=game_state.get_agent_state(i)
            if(st.get_position() is not None):
                ene.append((i,st))
        return ene

    def is_home(self,pos):
        #ali je polje naše
        mid=self.walls.width//2
        if(self.red):
            return pos[0]<mid
        else:
            return pos[0]>=mid

    def neighbors(self,pos):
        #sosednja polja enega polja
        res=[]
        for n in Actions.get_legal_neighbors(pos,self.walls):
            if(n!=pos):
                res.append(n)
        return res

    def next_pos(self,pos,action):
        #pozicija, če naredimo neko potezo
        dx,dy=Actions.direction_to_vector(action)
        return (int(pos[0]+dx),int(pos[1]+dy))

    def move(self,game_state,target,avoid=()):
        return self.move_any(game_state,[target],avoid)

    def move_any(self,game_state,targets,avoid=()):
        #BFS, do najbližjega cilja, izogiba se poljem v avoid
        pos=self.my_pos(game_state)
        goal=set(targets)
        if(pos in goal):
            return Directions.STOP
        seen=set()
        seen.add(pos)
        queue=[]
        for action in game_state.get_legal_actions(self.index):
            if(action==Directions.STOP):
                continue
            npos=self.next_pos(pos,action)
            if(npos in avoid or npos in seen):
                continue
            seen.add(npos)
            queue.append((npos,action))
        k=0
        while(k<len(queue)):
            cur,first=queue[k]
            k+=1
            if(cur in goal):
                return first
            for n in self.neighbors(cur):
                if(n not in seen and n not in avoid):
                    seen.add(n)
                    queue.append((n,first))
        return None

    def flee(self,game_state,threats):
        #izbere potezo, ki nas najbolj oddalji od najbližje grožnje
        pos=self.my_pos(game_state)
        baction=None
        bdist=None
        for action in game_state.get_legal_actions(self.index):
            npos=self.next_pos(pos,action)
            d=10000
            for t in threats:
                d=min(d,self.dist(npos,t))
            if(bdist is None or d>bdist):
                baction=action
                bdist=d
        return baction


class OffensiveReflexAgent(ReflexCaptureAgent):
    CARRY_BASE=7      #koliko hrane nosimo, preden gremo domov, ko smo tik ob meji
    CARRY_DIST=0.3      #koliko več hrane nosimo za vsako polje, ki smo oddaljeni od doma
    CARRY_MIN=2       #najmanj hrane, ki jo naberemo, preden gremo domov
    CARRY_MAX=20      #največ hrane, ki jo naberemo, preden gremo domov
    MGHOSTDIST=4      #razdalja najbližjega duha, pri kateri se ga izogibamo
    DANGER_RADIUS=1   #polja do te razdalje od duha so nevarna
    SCARED_SAFE=2     #duh, ki bo prestrašen le še toliko potez ali manj, je nevaren
    END_MARGIN=5      #rezerva potez, da pridemo domov pred koncem igre
    TRAP_MARGIN=-1     #rezerva potez pri odločanju, ali je slepa pot past
    SCARED_MARGIN=3   #rezerva potez pri jedenju hrane, ko so nasprotniki prestrašeni
    SCARED_CAPSULE=10 #če so nasprotniki prestrašeni dlje kot to, ne jej kapsul
    DEADLOCK_TURNS=40 #toliko krogov brez spremembe, če je remi, da naredimo plan pobrati eno hrano
    INVISIBLE_MARGIN=2 #nevidni duh je lahko za toliko potez bližje, kot ocenjuje Bayesov filter


    def max_food(self,pos):
        #koliko hrane lahko nosimo, preden se vrnemo domov, to je odvisno od razdalje do doma
        m=int(self.CARRY_BASE+self.CARRY_DIST*self.hdist(pos))
        if(m<self.CARRY_MIN):
            m=self.CARRY_MIN
        if(m>self.CARRY_MAX):
            m=self.CARRY_MAX
        return m

    def decide(self,game_state):
        bot=game_state.get_agent_state(self.index)
        pos=bot.get_position()
        food=self.get_food(game_state).as_list()
        capsules=self.get_capsules(game_state)
        #nevarni nasprotniki (niso prestrašeni in niso pacmani)
        ghosts=[]
        for index,st in self.visible_enemies(game_state):
            #nasprotnik ob meji se šteje kot duh
            if((not st.is_pacman or self.hdist(st.get_position())<=1) and st.scared_timer<=self.SCARED_SAFE):
                ghosts.append(st.get_position())
        #razdalja do najbližjega duh
        ghostd=10000
        for g in ghosts:
            ghostd=min(ghostd,self.dist(pos,g))
        #nevarna polja so polja blizu duhov na njihovi strani in slepe ulice
        danger=set()
        for g in ghosts:
            for c in self.enemy_side:
                if(self.dist(g,c)<=self.DANGER_RADIUS):
                    danger.add(c)
        danger.update(self.traps(pos,ghosts))
        #ko so nasprotniki še dolgo prestrašeni, druge kapsule ne pojemo, ker bi jo zapravili
        t=10000
        for i in self.get_opponents(game_state):
            st=game_state.get_agent_state(i)
            if(not st.is_pacman):
                t=min(t,st.scared_timer)
        if(t!=10000 and t>self.SCARED_CAPSULE):
            for c in capsules:
                danger.add(c)
        #pat na meji: nič se ne spremeni, mi pa ne vodimo -> varen izlet po eno hrano
        score=self.get_score(game_state)
        #pat šele po prvih 60 potezah (na začetku se nič ne spremeni, ker še nihče ni prišel do hrane)
        if(self.frozen_turns(game_state)>=self.DEADLOCK_TURNS and score<=0 and game_state.data.timeleft//4<=240):
            self.in_deadlock=True
        elif(bot.num_carrying==0 or score>0):
            #stanje se je spremenilo in ničesar ne nesemo domov: konec pata
            self.in_deadlock=False
        if(self.in_deadlock):
            #nosimo dovolj, da prevzamemo vodstvo
            if(bot.num_carrying>-score):
                action=self.move_any(game_state,self.home_border,avoid=danger)
                if(action is not None):
                    return action
            else:
                action=self.safe_trip(game_state,pos,food,danger)
                if(action is not None):
                    return action

        action=self.scared_eat(game_state,pos,food)
        if(action is not None):
            return action
        if(bot.num_carrying>0):
            #vrnemo se domov, če je hrane skoraj zmanjkalo, je nosimo dovolj, je duh blizu ali pa zmanjkuje časa
            if(len(food)<=2 or bot.num_carrying>=self.max_food(pos) or ghostd<=self.MGHOSTDIST or game_state.data.timeleft//4<=self.hdist(pos)+self.END_MARGIN):
                targets=list(self.home_border)
                if(ghostd<=self.MGHOSTDIST):
                    for c in capsules:
                        targets.append(c)
                action=self.move_any(game_state,targets,avoid=danger)
                if(action is None):
                    action=self.flee(game_state,ghosts)
                return action
        #če je duh blizu in so blizu kapsule, pojdi po kapsulo
        if(ghostd<=self.MGHOSTDIST and len(capsules)>0):
            action=self.move_any(game_state,capsules,avoid=danger)
            if(action is not None):
                return action
        maxd=10000
        #pobiraj najbližjo hrano, drugače probaj priti domov, ali beži od nasprotnika
        if(len(food)>0):
            action=self.move_any(game_state,food,avoid=danger)
            if(action is None and not bot.is_pacman and len(ghosts)>0):
                #mejo straži duh; premikamo se po najdlje možno od varnostnika
                best=None
                bv=None
                for b in self.home_border:
                    gd=10000
                    for g in ghosts:
                        gd=min(gd,self.dist(g,b))
                    v=gd-0.3*self.dist(pos,b)
                    if(bv is None or v>bv):
                        best=b
                        bv=v
                action=self.move(game_state,best,avoid=self.enemy_set)
            if(action is None):
                action=self.move_any(game_state,self.home_border,avoid=danger)
            if(action is None):
                action=self.flee(game_state,ghosts)
            return action
        return self.move_any(game_state,self.home_border,avoid=danger)

    def traps(self,pos,ghosts):
        #vrne slepe poti
        bad=set()
        if(len(ghosts)==0):
            return bad
        mydepth=self.depth.get(pos,0)
        myexit=self.exit.get(pos,pos)
        for s in self.dead_ends:
            e=self.exit[s]
            #če se slučajno znajdemo v slepi poti, ne blokiramo izhoda
            if(e==myexit and self.depth[s]<=mydepth):
                continue
            ghostd=10000
            for g in ghosts:
                ghostd=min(ghostd,self.dist(g,e))
            if(ghostd<=self.dist(pos,e)+2*self.depth[s]+self.TRAP_MARGIN):
                bad.add(s)
        return bad

    def safe_trip(self,game_state,pos,food,danger):
        #varen izlet po eno hrano, če smo v mrtvem stanju

        #ugotovimo stanja nasprotnikov
        ghosts=[]
        for o in self.get_opponents(game_state):
            st=game_state.get_agent_state(o)
            if(not st.is_pacman):
                p=st.get_position()
                margin=0
                if(p is None):
                    #nevidnega duha postavimo na najverjetnejše polje, z malo rezerve
                    p=self.estimate(o)
                    margin=self.INVISIBLE_MARGIN
                ghosts.append(((int(p[0]),int(p[1])),margin,st.scared_timer))
        best=None
        bestlen=None
        for f in food:
            dfood=self.dist(pos,f)
            ecell=self.closest(f,self.home_border)
            dhome=dfood+self.dist(f,ecell)
            safe=True
            for gpos,margin,scaredt in ghosts:
                if(scaredt<=dfood+1 and self.dist(gpos,f)-margin<=dfood+1):
                    safe=False
                if(scaredt<=dhome+1 and self.dist(gpos,ecell)-margin<=dhome+1):
                    safe=False
            if(safe and (best is None or dhome<bestlen)):
                best=f
                bestlen=dhome
        if(best is None):
            return None
        return self.move(game_state,best,avoid=danger)
        

    def scared_eat(self,game_state,pos,food):
        #jedenje hrane, ko so nasportniki prestrašeni
        t=10000
        for i in self.get_opponents(game_state):
            t=min(t,game_state.get_agent_state(i).scared_timer)
        #tako, da se vrnemo, preden je konec igre
        t=min(t,game_state.data.timeleft//4)
        best=None
        bestd=-1
        for f in food:
            if(self.dist(pos,f)+self.hdist(f)+self.SCARED_MARGIN<t):
                if(self.hdist(f)>bestd):
                    best=f
                    bestd=self.hdist(f)
        if(best is None):
            return None
        return self.move(game_state,best)


class DefensiveReflexAgent(OffensiveReflexAgent):
    FLEE_DIST=2          #ko smo prestrašeni, se od nasprotnika umaknemo, če je bližje od tega
    ALLIN_TIME=100       #ko izgubljamo in je do konca še toliko potez, branilec začne napadati
    SCARED_ATTACK=15     #ko je branilec prestrašen še toliko potez, gre v napad
    def register_initial_state(self,game_state):
        super().register_initial_state(game_state)
        self.last_food=set(self.get_food_you_are_defending(game_state).as_list())
        self.last_eaten = None  # zadnje mesto, kjer je nasprotnik pojedel hrano
        #izračuna polje, ki ga straži, to je polje, z najmanjšo dolžino do vseh naših hran
        food = list(self.last_food)
        bsquare = None
        btotal = None
        for b in self.home_border:
            total=0
            for f in food:
                total += self.dist(b,f)
            if btotal is None or total < btotal:
                bsquare=b
                btotal=total
        self.guard=bsquare
        self.build_contain(game_state)

    def decide(self,game_state):
        if(self.get_score(game_state)<0 and game_state.data.timeleft//4<self.ALLIN_TIME):
            return OffensiveReflexAgent.decide(self,game_state)
        bot=game_state.get_agent_state(self.index)
        pos=bot.get_position()
        if(bot.scared_timer>self.hdist(self.my_pos(game_state))):
            return OffensiveReflexAgent.decide(self,game_state)
        if(bot.is_pacman):
            danger=set()
            for index,st in self.visible_enemies(game_state):
                if(not st.is_pacman):
                    g=st.get_position()
                    danger.add(g)
                    for n in self.neighbors(g):
                        danger.add(n)
            action=self.move_any(game_state,self.home_border,avoid=danger)
            if(action is None):
                action=self.move_any(game_state,self.home_border)
            return action
        stay_home=self.enemy_set
        #najde ravnokar pojedeno hrano
        food=set(self.get_food_you_are_defending(game_state).as_list())
        self.update_guard(food)
        for f in self.last_food:
            if(f not in food):
                self.last_eaten=f
        self.last_food=food
        #ko pridemo do nazadnje pojedene hrane, ampak ne vidimo napadalca, predvidevamo, da je šel do najbližje hrane
        if(self.last_eaten is not None and pos==self.last_eaten):
            if(len(food)>0):
                self.last_eaten=self.closest(pos,list(food))
            else:
                self.last_eaten=None
        invader_home=False
        for i in self.get_opponents(game_state):
            if(game_state.get_agent_state(i).is_pacman):
                invader_home=True
        if(not invader_home):
            self.last_eaten=None
        invaders=[]
        for index,st in self.visible_enemies(game_state):
            if(st.is_pacman):
                invaders.append((st.get_position(),st.num_carrying))
        if(len(invaders)>0):
            #lovimo nasprotnika, ki nosi več hrane
            target=None
            bcarry=-1
            bd=None
            for p,carry in invaders:
                d=self.dist(pos,p)
                if(carry>bcarry or (carry==bcarry and d<bd)):
                    target=p
                    bcarry=carry
                    bd=d
            #Če smo prestrašeni, se oddaljimo od nasportnika
            if(bot.scared_timer>0):
                if(self.dist(pos,target)<=self.FLEE_DIST):
                    return self.flee(game_state,[target])
            #če je nasprotnik tik ob nas, ga pojemo
            elif(self.dist(pos,target)==1):
                return self.move(game_state,target,avoid=stay_home)
            if(bot.scared_timer==0):
                p=(int(target[0]),int(target[1]))
                action=self.contain(game_state,pos,p)
                if(action is not None):
                    return action
            action=self.move(game_state,target,avoid=stay_home)
            if(action is not None):
                return action
        #nasprotnika ne vidimo, a vemo, da je na naši strani (is_pacman je vedno viden):
        #lovimo ga na najverjetnejšem polju, najprej tistega, ki nosi največ hrane
        hidden=None
        hcarry=-1
        for o in self.get_opponents(game_state):
            st=game_state.get_agent_state(o)
            if(st.is_pacman and st.get_position() is None and st.num_carrying>hcarry):
                hidden=o
                hcarry=st.num_carrying
        if(hidden is not None):
            action=self.move(game_state,self.estimate(hidden),avoid=stay_home)
            if(action is not None):
                return action
        #nasprotnika ne vidimo, njegova pozicija je približno tam, kjer je nazadnje jedel
        if(self.last_eaten is not None):
            #pojdi do mesta nazadnje pojedene hrane
            action=self.move(game_state,self.last_eaten,avoid=stay_home)
            if(action is not None):
                return action
        return self.move(game_state,self.guard,avoid=stay_home)
    def update_guard(self,food):
        #straži mejno polje, ki je najbližje vsej hrani, ki nam je še ostala
        bsquare=None
        btotal=None
        for b in self.home_border:
            total=0
            for f in food:
                total+=self.dist(b,f)
            if(btotal is None or total<btotal):
                bsquare=b
                btotal=total
        if(bsquare is not None):
            self.guard=bsquare
    
    def build_contain(self,game_state):
        #izračunane vse kombinacije polja našega branilca in nasprotnega napadalca na nasi strani; ali je nasprotnik ujet na nai strani in nemore priti do kapsule s samo enim branilcem
        home=[]
        for c in self.all_cells:
            if(self.is_home(c)):
                home.append(c)
        #kam se lahko premaknemo s polja
        steps={}
        for c in home:
            steps[c]=[c]
            for n in self.neighbors(c):
                if(self.is_home(n)):
                    steps[c].append(n)
        capsules=set(self.get_capsules_you_are_defending(game_state))
        border=set(self.home_border)
        escape=set()
        q=[]
        gmove={}
        for h1 in home:
            for h2 in home:
                gmove[(h1,h2)]=len(steps[h1])
                if(h1==h2):
                    continue
                #če jih ne vidimo, ali pa so na kapsuli je pobegnil
                if(util.manhattan_distance(h1,h2)>5 or h2 in capsules):
                    escape.add((1,h1,h2))
                    escape.add((0,h1,h2))
                    q.append((0,h1,h2))
                    q.append((1,h1,h2))
                #če je na meji in je on na potezi, pobegne
                elif(h2 in border):
                    escape.add((0,h1,h2))
                    q.append((0,h1,h2))
        #od konca nazaj: pobeg razširimo na stanja tik pred tem
        k=0
        while(k<len(q)):
            who,h1,h2=q[k]
            k+=1
            if(who==0):
                #na potezi smo bili mi (s -> h1); stanje izgubimo šele, ko so slabe vse naše poteze
                for s in steps[h1]:
                    if(s==h2 or (1,s,h2) in escape):
                        continue
                    gmove[(s,h2)]-=1
                    if(gmove[(s,h2)]==0):
                        escape.add((1,s,h2))
                        q.append((1,s,h2))
            if(who==1):
                #na potezi je bil on (s -> h2); dovolj mu je ena poteza, ki vodi v pobeg
                for s in steps[h2]:
                    if(not s==h1 and not (0,h1,s) in escape):
                        escape.add((0,h1,s))
                        q.append((0,h1,s))
        self.escape=escape

    def contain(self,game_state,pos,epos):
        #izberemo tako potezo, da nasprotnik ne more pobegniti
        if(not self.is_home(pos) or not self.is_home(epos)):
            return None
        bd=None
        baction=None
        for m in game_state.get_legal_actions(self.index):
            np=self.next_pos(pos,m)
            if(not self.is_home(np)):
                continue
            if(np==epos):
                return m
            if((0,np,epos)in self.escape):
                continue
            d=self.dist(np,epos)
            if(bd is None or d<bd):
                bd=d
                baction=m
        return baction
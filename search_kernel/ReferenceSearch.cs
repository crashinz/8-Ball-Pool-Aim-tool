// Independent candidate-search kernel. Final shot validation stays in Python.
// No game assets, process access, networking or native input.
using System;
using System.Collections.Generic;
using System.Web.Script.Serialization;
public class InputCase {
    public double[][] Positions,Vertices,Pockets;
    public double[] Velocity,Rolling,Bounds;
    public double Side,Radius,MaxSeconds;
    public bool CaptureMotion;
}
public class OutputCase {
    public List<double[]>[] Paths,Motion;
    public int[] Pockets,Banks;
    public List<object[]> Events=new List<object[]>();
    public double Clock;
    public int FirstHit=-1;
    public bool Complete;
}
class ReferenceSearchProbe {
    const double Radius=3.800475/254.0;
    class Hit {public double At,Nx,Ny;public Hit(double t,double x,double y){At=t;Nx=x;Ny=y;}}
    static double Hypot(double x,double y){return Math.Sqrt(x*x+y*y);}
    static double CopySign(double value,double sign){return BitConverter.DoubleToInt64Bits(sign)<0?-Math.Abs(value):Math.Abs(value);}
    static double Circle(double[] p,double vx,double vy,double[] c,double radius,double duration) {
        double dx=p[0]-c[0],dy=p[1]-c[1],speed=vx*vx+vy*vy,along=dx*vx+dy*vy;
        if(speed<1e-20||along>=0)return double.NaN;
        double distance=dx*dx+dy*dy-radius*radius;
        if(distance< -1e-12)return double.NaN;
        double disc=along*along-speed*distance;
        if(disc<0)return double.NaN;
        double at=(-along-Math.Sqrt(disc))/speed;
        return at>=-1e-10&&at<=duration+1e-10?Math.Max(0,at):double.NaN;
    }
    class Geometry {
        InputCase input;double[][] segments;double upper,lower;
        public Geometry(InputCase value) {
            input=value;segments=new double[value.Vertices.Length][];
            for(int i=0;i<segments.Length;i++) {
                double[] a=value.Vertices[i],b=value.Vertices[(i+1)%segments.Length];
                double dx=b[0]-a[0],dy=b[1]-a[1],length=Hypot(dx,dy),tx=dx/length,ty=dy/length;
                segments[i]=new double[]{a[0],a[1],tx,ty,-ty,tx,length};
            }
            upper=Math.Max(value.Pockets[0][1],Math.Max(value.Pockets[1][1],value.Pockets[2][1]))+8.0/254;
            lower=Math.Min(value.Pockets[3][1],Math.Min(value.Pockets[4][1],value.Pockets[5][1]))-8.0/254;
        }
        public int Pocket(double[] p,double[] v,double dt) {
            if(p[1]>=upper&&p[1]<=lower)return -1;
            for(int i=0;i<6;i++) {
                double dx=input.Pockets[i][0]-p[0],dy=input.Pockets[i][1]-p[1],d=dx*dx+dy*dy;
                if(d<(8.0/254)*(8.0/254)) {
                    v[0]+=dx*120*dt;v[1]+=dy*120*dt;
                    if(d<input.Radius*input.Radius)return i;
                }
            }
            return -1;
        }
        public Hit Contact(double[] p,double[] v,double duration) {
            double x=p[0],y=p[1],vx=v[0],vy=v[1],ex=x+vx*duration,ey=y+vy*duration;
            double[] b=input.Bounds;
            if(Math.Min(x,ex)>b[0]&&Math.Max(x,ex)<b[2]&&Math.Min(y,ey)>b[1]&&Math.Max(y,ey)<b[3])return null;
            Hit hit=null;double limit=duration;
            foreach(double[] s in segments) {
                double vn=vx*s[4]+vy*s[5];if(vn>=-1e-12)continue;
                double d=(x-s[0])*s[4]+(y-s[1])*s[5],at=(input.Radius-d)/vn;
                if(at< -1e-10||at>limit+1e-10)continue;
                double along=(x+vx*at-s[0])*s[2]+(y+vy*at-s[1])*s[3];
                if(along>=-1e-10&&along<=s[6]+1e-10){limit=Math.Max(0,at);hit=new Hit(limit,s[4],s[5]);}
            }
            foreach(double[] point in input.Vertices) {
                double at=Circle(p,vx,vy,point,input.Radius,limit);if(double.IsNaN(at))continue;
                double dx=x+vx*at-point[0],dy=y+vy*at-point[1],size=Hypot(dx,dy);
                if(size<1e-12)continue;
                limit=at;hit=new Hit(at,dx/size,dy/size);
            }
            return hit;
        }
    }
    static void Cloth(double[] v,double[] q,double dt) {
        if(v[0]==0&&v[1]==0&&q[0]==0&&q[1]==0)return;
        double sx=v[0]-q[0],sy=v[1]-q[1],slip=Hypot(sx,sy),sliding=Math.Min(dt,slip/(3.5*(196.0/254)));
        if(slip>1e-12){double impulse=(196.0/254)*sliding,ax=impulse*sx/slip,ay=impulse*sy/slip;v[0]-=ax;v[1]-=ay;q[0]+=2.5*ax;q[1]+=2.5*ay;}
        double remaining=dt-sliding;
        if(remaining>0){double factor=Math.Max(0,1-(10.878/254)*remaining/Math.Max(Hypot(v[0],v[1]),1e-12));v[0]*=factor;v[1]*=factor;q[0]=v[0];q[1]=v[1];}
    }
    static double Reflect(double[] v,double[] q,double side,Hit hit) {
        double nx=hit.Nx,ny=hit.Ny,tx=-ny,ty=nx;
        double vn=v[0]*nx+v[1]*ny,vt=v[0]*tx+v[1]*ty,qn=q[0]*nx+q[1]*ny,qt=q[0]*tx+q[1]*ty;
        double slip=vt-side,friction=CopySign(Math.Min(Math.Abs(slip)/6.25,.16*Math.Abs(vn)),slip);
        qn-=.54*vn;vn*= -.804;vt-=friction;side+=6.25*friction;
        v[0]=vn*nx+vt*tx;v[1]=vn*ny+vt*ty;q[0]=qn*nx+qt*tx;q[1]=qn*ny+qt*ty;return side;
    }
    static void Capture(int i,int pocket,double at,double[][] p,double[][] v,double[][] q,bool[] active,OutputCase result) {
        result.Pockets[i]=pocket;active[i]=false;v[i][0]=v[i][1]=q[i][0]=q[i][1]=0;
        result.Paths[i].Add((double[])p[i].Clone());result.Events.Add(new object[]{"pocket",at,i,pocket});
    }
    static void Advance(double[][] p,double[][] v,double[][] q,double[] z,bool[] active,Geometry geometry,double dt,OutputCase result) {
        int n=p.Length;double remaining=dt;
        for(int loop=0;loop<Math.Max(64,4*n*n);loop++) {
            double earliest=remaining;int kind=0,one=-1,two=-1;Hit rail=null;bool[] travelling=new bool[n];
            for(int i=0;i<n;i++)travelling[i]=active[i]&&(v[i][0]!=0||v[i][1]!=0);
            for(int i=0;i<n;i++) {
                if(!active[i])continue;
                for(int j=i+1;j<n;j++) {
                    if(!active[j]||!(travelling[i]||travelling[j]))continue;
                    double vx=v[i][0]-v[j][0],vy=v[i][1]-v[j][1],dx=p[j][0]-p[i][0],dy=p[j][1]-p[i][1],along=vx*dx+vy*dy;
                    if(along<=0)continue;
                    double at=Circle(p[i],vx,vy,p[j],2*Radius,earliest);
                    if(along>1e-14&&Hypot(dx,dy)<2*Radius)at=0;
                    if(!double.IsNaN(at)&&(kind==0||at<earliest-1e-12)){earliest=at;kind=1;one=i;two=j;}
                }
                int pocket=geometry.Pocket(p[i],v[i],earliest);
                if(pocket>=0){Capture(i,pocket,result.Clock-remaining,p,v,q,active,result);travelling[i]=false;continue;}
                travelling[i]=v[i][0]!=0||v[i][1]!=0;
                if(!travelling[i])continue;
                Hit hit=geometry.Contact(p[i],v[i],earliest);
                if(hit!=null&&(kind==0||hit.At<earliest-1e-12)){earliest=hit.At;kind=2;one=i;rail=hit;}
            }
            for(int i=0;i<n;i++)if(travelling[i]){p[i][0]+=v[i][0]*earliest;p[i][1]+=v[i][1]*earliest;}
            remaining=Math.Max(0,remaining-earliest);if(kind==0)return;
            double time=result.Clock-remaining;result.Paths[one].Add((double[])p[one].Clone());
            if(kind==1) {
                double dx=p[two][0]-p[one][0],dy=p[two][1]-p[one][1],size=Hypot(dx,dy);
                if(size<1e-14)throw new Exception("Coincident centers");
                dx/=size;dy/=size;double impulse=(v[one][0]-v[two][0])*dx+(v[one][1]-v[two][1])*dy;
                if(impulse<=0)throw new Exception("Non-approaching contact");
                v[one][0]-=dx*impulse;v[two][0]+=dx*impulse;v[one][1]-=dy*impulse;v[two][1]+=dy*impulse;
                result.Paths[two].Add((double[])p[two].Clone());result.Events.Add(new object[]{"ball",time,one,two});
                if(result.FirstHit<0&&one==0)result.FirstHit=two;
            } else {z[one]=Reflect(v[one],q[one],z[one],rail);result.Banks[one]++;result.Events.Add(new object[]{"rail",time,one,null});}
            if(remaining<=1e-12)return;
        }
        throw new Exception("Unresolved contact chain");
    }
    static OutputCase Simulate(InputCase input) {
        int n=input.Positions.Length;
        if(n<1||n>16||input.Vertices.Length!=46||input.Pockets.Length!=6||input.MaxSeconds<=0||input.MaxSeconds>80)throw new Exception("Invalid fixture");
        var result=new OutputCase{Paths=new List<double[]>[n],Motion=new List<double[]>[n],Pockets=new int[n],Banks=new int[n]};
        double[][] p=input.Positions,v=new double[n][],q=new double[n][];double[] z=new double[n];bool[] active=new bool[n];
        for(int i=0;i<n;i++){v[i]=new double[2];q[i]=new double[2];active[i]=true;result.Pockets[i]=-1;result.Paths[i]=new List<double[]>{(double[])p[i].Clone()};result.Motion[i]=new List<double[]>{(double[])p[i].Clone()};}
        v[0]=input.Velocity;q[0]=input.Rolling;z[0]=input.Side;var geometry=new Geometry(input);double sample=0;int steps=0;
        while(result.Clock<input.MaxSeconds&&steps<16000) {
            var moving=new List<int>();for(int i=0;i<n;i++)if(active[i]&&(v[i][0]!=0||v[i][1]!=0||q[i][0]!=0||q[i][1]!=0))moving.Add(i);
            if(moving.Count==0)break;
            double dt=Math.Min(.005,input.MaxSeconds-result.Clock);result.Clock+=dt;steps++;
            Advance(p,v,q,z,active,geometry,dt,result);
            for(int i=0;i<n;i++)if(active[i]){Cloth(v[i],q[i],dt);if(z[i]!=0)z[i]=CopySign(Math.Max(0,Math.Abs(z[i])-9.8*Radius*dt),z[i]);}
            if(input.CaptureMotion)for(int i=0;i<n;i++)if(active[i]){double[] last=result.Motion[i][result.Motion[i].Count-1];if(last[0]!=p[i][0]||last[1]!=p[i][1])result.Motion[i].Add((double[])p[i].Clone());}
            if(result.Clock>=sample){foreach(int i in moving)if(active[i])result.Paths[i].Add((double[])p[i].Clone());sample=result.Clock+.04;}
        }
        result.Complete=true;for(int i=0;i<n;i++)if(active[i]){result.Paths[i].Add((double[])p[i].Clone());if(v[i][0]!=0||v[i][1]!=0||q[i][0]!=0||q[i][1]!=0)result.Complete=false;}
        return result;
    }
    static void Main() {
        var json=new JavaScriptSerializer{MaxJsonLength=16*1024*1024};string line;
        while((line=Console.ReadLine())!=null)try{Console.WriteLine(json.Serialize(Simulate(json.Deserialize<InputCase>(line))));}
        catch(Exception error){Console.WriteLine(json.Serialize(new Dictionary<string,object>{{"error",error.Message}}));}
    }
}

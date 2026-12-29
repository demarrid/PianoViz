// Local flare and rising embers. Each note owns its clock and seed.
float2 p = World.xz-Layout.xy;
float2 a = abs(p);
float flare = 9*exp2(-length(p/float2(6,5))) + 3*exp2(-a.x/18-a.y/1.3);
float mist = .66*exp2(-length(p/float2(12,24)));
// Advect fine wisps upward from the contact point.
float flow = p.y*.105-Phase*8+Layout.z;
float swirl = sin(flow+sin(flow*.63+p.x*.18)) + .46*sin(flow*2.13-p.x*.27);
float plume = abs(p.x + (4+.11*a.y)*swirl);
mist += .43*exp2(-plume/5-a.y/38)*saturate(Phase*6-a.y/33);
float sparks = 0;
if (a.x < 74 && a.y < 166)
{
    [loop] for (int i=0; i<48; ++i)
    {
        float3 rnd = frac((i+1+Layout.z*47)*float3(.7548777,.5698403,.438579));
        rnd = frac((rnd.xxy+rnd.yzz)*rnd.zyx*37.9);
        float life = .38+.64*rnd.z;
        float t = frac(Phase/life+rnd.x);
        if (t*life > Phase) continue;
        float y = t*(1.45-.45*t)*(28+123*rnd.z*rnd.z);
        float x = (rnd.y-.5)*(13+110*t)+sin(9*t+31*rnd.x)*6*t;
        float2 offset = (p-float2(x,y))/float2(.65+.68*rnd.x,1+1.6*rnd.z);
        sparks += saturate(1.4-dot(offset,offset)*.61)*(1-t)*(1-t)*7;
    }
}
float3 hue = pow(saturate(Tint.rgb),1.4);
return float4(hue*(mist+flare+sparks)+.18*(flare+sparks),Strength*(1-smoothstep(58,89,a.x))*(1-smoothstep(130,179,a.y)));

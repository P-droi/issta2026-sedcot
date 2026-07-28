#include<stdio.h>
#include<stdlib.h>

int main(void)
{
    long n,a[200000],i,j,k,as[200000],suml,sumr,p,q,r,s,ans,temp,max,min,maxl,minl,maxr,minr;

    scanf("%ld",&n);
    for ( i = 0; i < n; i++)
    {
        scanf("%ld",a+i);
    }
    
    for ( i = 0; i < n; i++)
    {
        if(i==0) as[0]=a[0];
        else as[i]=as[i-1]+a[i];
    }

    ans=as[n-1];

    i=0;
    k=2;
    for(j=1;j<=n-3;j++)
    {
        suml=as[j];
        for(;i<=j-1;i++)
        {
            if(as[i]>=(suml+1)/2) break;
        }
        if(i!=0&&labs(as[i-1]-suml/2)<=labs(as[i]-(suml+1)/2)) i--;

        sumr=as[n-1]-as[j];
        if(j>=k) k=j+1;
        for(;k<=n-2;k++)
        {
            if(as[k]-as[j]>=(sumr+1)/2) break;
        }
        if(k!=j+1&&labs(as[k-1]-as[j]-sumr/2)<=labs(as[k]-as[j]-(sumr+1)/2)) k--;

        p=as[i];q=as[j]-as[i];r=as[k]-as[j];s=as[n-1]-as[k];
        maxl=(p>q)? p:q;
        minl=(p<q)? p:q;
        maxr=(r>s)? r:s;
        minr=(r<s)? r:s;
        max=(maxl>maxr)? maxl:maxr;
        min=(minl<minr)? minl:minr;
        temp=max-min;
        if(ans>=temp) ans=temp;
    }

    printf("%ld",ans);

    return 0;
}
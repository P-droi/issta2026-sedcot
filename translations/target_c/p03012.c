#include<stdio.h>
int main()
{
    int i,j,k,na,c,v,def,dsdsf,dfssfds,sdfdsfd,n;
    scanf("%d",&n);

    int ara[n];
    for(i=0;i<n;i++) scanf("%d",&ara[i]);

    int mn=1000;
    for(i=0;i<n;i++){
        int sum1=0,sum2=0;
        for(j=0;j<=i;j++) sum1=sum1+ara[j];
        for(j=i+1;j<n;j++) sum2+=ara[j];

        int dif=abs(sum1-sum2);
        if(dif<mn) mn=dif;

    }

    printf("%d\n",mn);

}

#include  <stdio.h>

int main(void)
{
    long long int a,b=1,c,d=1000000000000000000;
    scanf("%lld",&a);
    
    for(int i=0;i<a;i++)
    {
        scanf("%lld",&c);
        if(c==0)
        {
            printf("0");
            return 0;
        }
        
        b = b * c;
        if(c>d)
        {
            b=-1;
        }
            
        d = d / c;
    }
    
    printf("%lld",b);
    return 0;
}